#!/usr/bin/env python3
"""Runtime-loaded exp/sin/cos versus MPFR and retained pre-Estrin series.

MPFR at 256 and 384 bits must agree after binary64 rounding. This is a
sampled accuracy gate, not a proof of correct rounding. All finite exp,
full-range sin/cos, and reduced kernels allow 3 ULP (4 for retained series).
The full-range reducer is checked independently by e3_fullrange.py.
"""
import argparse
import ast
import ctypes as ct
import ctypes.util
from decimal import Decimal, localcontext
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import random
import re
import resource
import struct
import subprocess
import tempfile
from fixture_source import unsafe_tasks

ROOT = Path(__file__).resolve().parents[2]
NAMES = ('poly_sin', 'poly_cos', 'sin', 'cos', 'exp')
MASK = (1 << 64) - 1
SIGN = 1 << 63
INF = 0x7ff0000000000000
RETAINED = ROOT / 'tools/fast/fixtures/f64_series_reference.sov'
SCALE_REFERENCE = ROOT / 'tools/fast/fixtures/f64_exp_estrin_reference.sov'
REDUCTION_REFERENCE = ROOT / 'tools/fast/fixtures/f64_reduction_reference.sov'
REDUCTION_BOUNDARIES = (4605249457297304854, 4612488097114038737)
EXP_REFERENCE = ROOT / 'tools/fast/fixtures/f64_exp_taylor_reference.sov'
SMALL_TRIG_REFERENCE = ROOT / 'tools/fast/fixtures/f64_small_trig_reference.sov'


def bits(x):
    return struct.unpack('<Q', struct.pack('<d', x))[0]


def value(raw):
    return struct.unpack('<d', struct.pack('<Q', raw))[0]


def ulps(a, b):
    def ordered(raw):
        return (~raw & MASK) if raw & SIGN else raw | SIGN
    return abs(ordered(bits(a)) - ordered(bits(b)))


class MP(ct.Structure):
    _fields_ = [('prec', ct.c_long), ('sign', ct.c_int), ('exp', ct.c_long), ('limbs', ct.POINTER(ct.c_ulong))]


class Reference:
    def __init__(self):
        library = ctypes.util.find_library('mpfr')
        if not library:
            raise RuntimeError('MPFR is required for the independent numerical gate')
        self.mp = ct.CDLL(library)
        self.mp.mpfr_init2.argtypes = [ct.POINTER(MP), ct.c_long]
        self.mp.mpfr_clear.argtypes = [ct.POINTER(MP)]
        self.mp.mpfr_set_d.argtypes = [ct.POINTER(MP), ct.c_double, ct.c_int]
        self.mp.mpfr_get_d.argtypes = [ct.POINTER(MP), ct.c_int]
        self.mp.mpfr_get_d.restype = ct.c_double
        self.mp.mpfr_get_version.restype = ct.c_char_p
        self.version = self.mp.mpfr_get_version().decode()
        self.states = []
        for precision in (256, 384):
            a, b = MP(), MP()
            self.mp.mpfr_init2(ct.byref(a), precision)
            self.mp.mpfr_init2(ct.byref(b), precision)
            self.states.append((a, b))
        for name in ('sin', 'cos', 'exp'):
            getattr(self.mp, 'mpfr_' + name).argtypes = [ct.POINTER(MP), ct.POINTER(MP), ct.c_int]
        self.mp.mpfr_exp2.argtypes = [ct.POINTER(MP), ct.POINTER(MP), ct.c_int]
        self.cache = {}

    def get(self, name, raw):
        key = (name, raw)
        if key not in self.cache:
            results = []
            for a, b in self.states:
                self.mp.mpfr_set_d(ct.byref(a), value(raw), 0)
                getattr(self.mp, 'mpfr_' + name)(ct.byref(b), ct.byref(a), 0)
                results.append(self.mp.mpfr_get_d(ct.byref(b), 0))
            assert bits(results[0]) == bits(results[1]) or all(math.isnan(x) for x in results), ('reference precision disagreement', name, hex(raw))
            self.cache[key] = results[0]
        return self.cache[key]

    def exp2_table(self):
        result = []
        for j in range(32):
            rounded = []
            for a,b in self.states:
                self.mp.mpfr_set_d(ct.byref(a), j/32, 0)
                self.mp.mpfr_exp2(ct.byref(b), ct.byref(a), 0)
                rounded.append(bits(self.mp.mpfr_get_d(ct.byref(b), 0)))
            assert rounded[0] == rounded[1], ('exp2 table precision',j)
            result.append(rounded[0])
        return result


    def close(self):
        for pair in self.states:
            for item in pair:
                self.mp.mpfr_clear(ct.byref(item))


def neighbors(x, radius=2):
    yield x
    for direction in (-math.inf, math.inf):
        y = x
        for _ in range(radius):
            y = math.nextafter(y, direction)
            yield y


def inputs():
    rng = random.Random(0xE571164)
    tiny = [value((s << 63) | raw) for s in (0, 1) for raw in
            (0, 1, 2, 3, 1 << 51, (1 << 52) - 1, 1 << 52, (1 << 52) + 1)]
    special = [value((s << 63) | INF | m) for s in (0, 1)
               for m in (0, 1, 1 << 51, (1 << 52) - 1)]
    reduced = tiny + [i * (math.pi / 4) / 4096 for i in range(-4096, 4097)]
    reduced += [rng.uniform(-math.pi / 4, math.pi / 4) for _ in range(2048)]
    for x in (-math.pi/4, math.pi/4, -math.log(2)/2, math.log(2)/2):
        reduced += list(neighbors(x, 4))
    full = tiny + [rng.uniform(-1e8, 1e8) for _ in range(2048)]
    full += [rng.uniform(-32, 32) for _ in range(2048)]
    for q in list(range(-128, 129)) + [rng.randint(-63661977, 63661977) for _ in range(512)]:
        full += list(neighbors(q * math.pi / 2))
    all_exponents = [value((s << 63) | (e << 52) | rng.getrandbits(52))
                     for e in range(2047) for s in (0, 1)]
    full += all_exponents + special
    # Both signs at every neighbor around the actual roundi quadrant edges.
    for boundary in REDUCTION_BOUNDARIES:
        full += [value(raw | (sign << 63)) for raw in range(boundary-128,boundary+129) for sign in (0,1)]
    exps = tiny + special
    for k in range(-1076, 1027):
        exps += list(neighbors(k * math.log(2), 1))
        exps += list(neighbors((k + .5) * math.log(2), 1))
    exps += [rng.uniform(-746, 711) for _ in range(4096)]
    for x in (-746.0, -745.1332191019411, -744.4400719213812, -708.3964185322641, 709.782712893384, 710.0):
        exps += list(neighbors(x, 32))
    exps += all_exponents
    # Both sides of the small-kernel cutoff, directly and after reduction.
    for raw in range(bits(.125)-128,bits(.125)+129):
        for sign in (0,1): reduced.append(value(raw | (sign<<63)))
    for q in (-4,-3,-2,-1,0,1,2,3,4):
        for sign in (-1,1):
            full += list(neighbors(q*math.pi/2+sign*.125,32))
    # Every table residue in multiple binades, ties, and both fast-path edges.
    table_bins = set(range(-96,97))
    for exponent in (-1009,-512,-1,0,1,512,1009):
        table_bins.update(exponent*32+j for j in range(32))
    for k in sorted(table_bins):
        exps += list(neighbors((k+.5)*math.log(2)/32,4))
    for x in (-700.,700.): exps += list(neighbors(x,64))
    return [(op, bits(x)) for op, xs in enumerate((reduced, reduced, full, full, exps)) for x in xs]


IO = '''evaluate data out n:
    i: 0
    as long as i < n
        op: peek_i64(data,i * 16)
        x: peek_i64(data,i * 16 + 8)
        y: 0
        r: x
        q: 0
        if op is 0
            y: f64_poly_sin(x)
        if op is 1
            y: f64_poly_cos(x)
        if op is 2
            y: f64_sin(x)
        if op is 3
            y: f64_cos(x)
        if op is 4
            y: f64_exp(x)
        if op >= 2
            if op <= 3
                if band(x,9223372036854775807) < 9218868437227405312
                    r: f64_red(x)
                    q: band(f64_rq,3)
        poke_i64(out,i * 24,y)
        poke_i64(out,i * 24 + 8,r)
        poke_i64(out,i * 24 + 16,q)
        i: i + 1
    return 0
main:
    n: CASE_COUNT
    data: _sov_alloc(n * 16)
    out: _sov_alloc(n * 24)
    have: 0
    as long as have < n * 16
        at: data + have
        left: n * 16 - have
        got: syscall(0,0,at,left,0,0,0)
        if got <= 0
            return 1
        have: have + got
    evaluate(data,out,n)
    sent: 0
    as long as sent < n * 24
        at: out + sent
        left: n * 24 - sent
        got: syscall(1,1,at,left,0,0,0)
        if got <= 0
            return 1
        sent: sent + got
    return 0
'''


def function(source, name):
    found = re.search(r'^(?:private )?' + name + r' [^\n]*:\n.*?(?=^[A-Za-z_]|\Z)', source, re.M | re.S)
    assert found, ('missing function', name)
    return found.group()


def add(a, b):
    result = dict(a)
    for k, v in b.items():
        result[k] = result.get(k, Fraction(0)) + v
    return {k: v for k, v in result.items() if v}


def multiply(a, b):
    result = {}
    for i, x in a.items():
        for j, y in b.items():
            result[i+j] = result.get(i+j, Fraction(0)) + x*y
    return {k: v for k, v in result.items() if v}


def polynomial_proof(library):
    """Expand actual source with rational arithmetic, including stored coefficients."""
    result = []
    for name, degrees in [('exp', range(15)), ('poly_sin', range(1, 20, 2)), ('poly_cos', range(0, 19, 2))]:
        body = function(library, 'f64_' + name)
        if name == 'exp':
            body = body[body.index('    # Degree-14'):]
            final = re.search(r'^    s:.*$',body,re.M)
            assert final, 'missing exp polynomial result'
            body = body[:final.end()]
        if name.startswith('poly_'):
            body = body[body.index('    if band(r,9223372036854775807) > 4605249457297304888'):]
        env = {'r': {1: Fraction(1)}}
        def expression(node):
            if isinstance(node, ast.Name):
                return env[node.id]
            if isinstance(node, (ast.Constant, ast.BinOp)):
                def integer(n):
                    if isinstance(n, ast.Constant) and isinstance(n.value, int): return n.value
                    if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Sub): return integer(n.left) - integer(n.right)
                    raise AssertionError('not an integer bit literal')
                return {0: Fraction.from_float(value(integer(node) & MASK))}
            assert isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and len(node.args) == 2
            a, b = map(expression, node.args)
            if node.func.id == 'f64_add': return add(a, b)
            assert node.func.id == 'f64_mul', node.func.id
            return multiply(a, b)
        polynomial = None
        for line in body.splitlines():
            line = line.strip()
            if not line or line.startswith(('#','f64_','if ','return f64_series_')): continue
            if line.startswith('return '):
                polynomial = expression(ast.parse(line[7:], mode='eval').body)
            else:
                variable, expr = line.split(':', 1)
                env[variable] = expression(ast.parse(expr.strip(), mode='eval').body)
        if name == 'exp': polynomial = env['s']
        expected = {}
        for degree in degrees:
            sign = 1 if name == 'exp' else (-1) ** (degree // 2)
            expected[degree] = Fraction.from_float(float(Fraction(sign, math.factorial(degree))))
        assert polynomial == expected, ('polynomial coefficient mismatch', name)
        result.append(dict(function=name, degree=max(degrees), coefficients=len(expected), exact_rational_expansion=True))
    return result


def small_polynomial_proof(library):
    """Exact stored-coefficient expansion; real Taylor bounds exclude FP evaluation."""
    result = []
    radius = Fraction(1, 8)
    for suffix, degree in [('sin', 11), ('cos', 10)]:
        body = function(library, 'f64_poly_' + suffix)
        header = '    if band(r,9223372036854775807) <= 4593671619917905920\n'
        assert body.count(header) == 1, ('small trig dispatch', suffix)
        stop = body.index('    if band(r,9223372036854775807) > 4605249457297304888')
        body = body[body.index(header) + len(header):stop]
        env = {'r': {1: Fraction(1)}}

        def expression(node):
            if isinstance(node, ast.Name):
                return env[node.id]
            if isinstance(node, ast.Constant):
                return {0: Fraction.from_float(value(node.value))}
            assert isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and len(node.args) == 2
            left, right = map(expression, node.args)
            if node.func.id == 'f64_add':
                return add(left, right)
            if node.func.id == 'f64_sub':
                return add(left, {power: -coefficient for power, coefficient in right.items()})
            assert node.func.id == 'f64_mul', node.func.id
            return multiply(left, right)

        polynomial = None
        for line in body.splitlines():
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            if line.startswith('return '):
                polynomial = expression(ast.parse(line[7:], mode='eval').body)
            else:
                name, source = line.split(':', 1)
                env[name] = expression(ast.parse(source.strip(), mode='eval').body)
        start = 1 if suffix == 'sin' else 0
        exact = {power: Fraction((-1)**(power//2), math.factorial(power))
                 for power in range(start, degree+1, 2)}
        expected = {power: Fraction.from_float(float(coefficient)) for power, coefficient in exact.items()}
        assert polynomial == expected, ('small polynomial mismatch', suffix)
        tail = radius**(degree+2) / math.factorial(degree+2)
        coefficient_error = sum(abs(expected[power]-coefficient) * radius**power
                                for power, coefficient in exact.items())
        result.append(dict(function='f64_poly_' + suffix, degree=degree,
                           radius='1/8', cutoff_bits=4593671619917905920,
                           exact_rational_expansion=True, coefficients=len(expected),
                           real_arithmetic_taylor_tail_bound=float(tail),
                           stored_coefficient_absolute_error_bound=float(coefficient_error),
                           limits='real bounds exclude binary64 evaluation; total error sampled against dual-precision MPFR'))
    return result


def fast_exp_proof(library):
    """Reproduce rounded constants and expand the actual degree-six kernel.

    The tail bound is for exact real arithmetic on |r|<=.011, before stored
    coefficient rounding or binary64 evaluation. MPFR samples measure total
    numerical error independently; this is not a correct-rounding proof.
    """
    derivations = []
    for precision in (100,160):
        with localcontext() as context:
            context.prec = precision
            ln2 = Decimal(2).ln()
            table = [bits(float((ln2*Decimal(j)/32).exp())) for j in range(32)]
            reciprocal = bits(float(32/ln2))
            a = Decimal('.011')
            tail = a.exp()*a**7/Decimal(math.factorial(7))
            coefficient_error = sum(abs(Decimal.from_float(float(Fraction(1,math.factorial(i))))-
                                        Decimal(1)/Decimal(math.factorial(i)))*a**i for i in range(7))
            derivations.append((table,reciprocal))
    assert derivations[0] == derivations[1], 'table/reciprocal precision disagreement'
    table,reciprocal = derivations[0]
    independent = Reference()
    try: assert table == independent.exp2_table(), 'table differs from independent MPFR exp2'
    finally: independent.close()
    body = function(library,'f64_exp'); helper = function(library,'f64_exp_table')
    for j,raw in enumerate(table):
        assert re.search(r'^private F64ET'+str(j)+r': '+str(j)+r'$',library,re.M), ('table index',j)
        assert helper.count('        F64ET'+str(j)+':\n            return '+str(raw)+'\n') == 1, ('table entry',j)
    assert body.count('scaled: f64_mul(x,'+str(reciprocal)+')') == 1
    assert body.count('rounded: f64_add(scaled,4843621399236968448)') == 1
    assert body.count('k: rounded - 4843621399236968448') == 1
    assert body.count('kf: f64_sub(rounded,4843621399236968448)') == 1
    assert body.count('if band(x,9223372036854775807) <= '+str(bits(700.))) == 1
    for original in (4604418534311723008,4461442080421002358):
        assert body.count('f64_mul(kf,'+str(bits(value(original)/32))+')') == 1
    assert body.count('tab: f64_exp_table(band(k,31))') == 1
    assert body.count('return mantissa + bshl(bsar(k,5),52)') == 1
    begin = body.index('        r2:')
    end = re.search(r'^        polynomial:.*$',body,re.M).end()
    env = {'r': {1:Fraction(1)}}
    # t=RN(x*c), k=RN(t). |t-x*c|<2^-38 at |x|<=700.
    # Each split product/subtraction is separately rounded. Conservative
    # absolute error bounds follow from their magnitude binades, not samples.
    c = Fraction.from_float(value(reciprocal))
    hi = Fraction.from_float(value(4604418534311723008)/32)
    lo = Fraction.from_float(value(4461442080421002358)/32)
    residual = (Fraction(1,2)+Fraction(1,2**38))/c + 32318*abs(1/c-hi-lo)
    residual += Fraction(1,2**43)+Fraction(3,2**52)
    radius = Fraction(11,1000)
    assert residual < radius
    assert 32318*abs(hi) < 1024 and 32318*abs(lo) < 1
    intervals = {'r':(-radius,radius)}
    def interval(node):
        if isinstance(node,ast.Name): return intervals[node.id]
        if isinstance(node,ast.Constant):
            v = Fraction.from_float(value(node.value)); return v,v
        a,b = map(interval,node.args)
        if node.func.id=='f64_add': lower,upper = a[0]+b[0],a[1]+b[1]
        else:
            products = [x*y for x in a for y in b]
            lower,upper = min(products),max(products)
        assert max(abs(lower),abs(upper)) < 2, 'roundoff bound binade'
        rounding = Fraction(1,2**52)
        return lower-rounding,upper+rounding
    def expression(node):
        if isinstance(node,ast.Name): return env[node.id]
        if isinstance(node,ast.Constant): return {0:Fraction.from_float(value(node.value))}
        assert isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and len(node.args)==2
        a,b = map(expression,node.args)
        if node.func.id=='f64_add': return add(a,b)
        assert node.func.id=='f64_mul'
        return multiply(a,b)
    for line in body[begin:end].splitlines():
        name,source = line.strip().split(':',1)
        node = ast.parse(source.strip(),mode='eval').body
        env[name] = expression(node)
        intervals[name] = interval(node)
    expected = {i:Fraction.from_float(float(Fraction(1,math.factorial(i)))) for i in range(7)}
    assert env['polynomial']==expected, 'fast exp polynomial mismatch'
    tab_min,tab_max = min(map(lambda raw:Fraction.from_float(value(raw)),table)),max(map(lambda raw:Fraction.from_float(value(raw)),table))
    lower,upper = intervals['polynomial']
    mantissa_lower = tab_min*lower-Fraction(1,2**52)
    mantissa_upper = tab_max*upper+Fraction(1,2**52)
    assert Fraction(1,2) < mantissa_lower and mantissa_upper < 2, 'normal mantissa bound'
    # A conservative exact bound establishes normal scaling and i64 safety.
    # |scaled|<32318; shift addition rounds to an integer in that range.
    bound = Fraction(700)*Fraction.from_float(value(reciprocal))
    assert bound < 32318-Fraction(1,2)
    assert (1022-1010)>0 and (1023+1009)<2047
    return dict(table_entries=32,degree=6,coefficient_precisions=[100,160],coefficient_bits_agree=True,
                table_sha256=hashlib.sha256(struct.pack('<32Q',*table)).hexdigest(),
                table_independent_mpfr_exp2=True,exact_rational_residual_bound=str(float(residual)),
                exact_rational_evaluation_interval=[str(float(lower)),str(float(upper))],
                exact_rational_mantissa_interval=[str(float(mantissa_lower)),str(float(mantissa_upper))],
                reciprocal_bits=reciprocal,exact_rational_source_expansion=True,
                real_arithmetic_radius='.011',real_arithmetic_taylor_tail_bound=str(tail),
                stored_coefficient_absolute_error_bound=str(coefficient_error),
                integer_k_absolute_bound=32318,scale_exponent_bounds=[-1010,1009],
                output_normal_exponent_bounds=[12,2032],
                limits='real polynomial bounds exclude floating evaluation; sampled total error checked with MPFR')


def reduction_proof(library):
    """Endpoint proof for the monotone, separately rounded original dispatch.

    Multiplication by the fixed positive reciprocal and addition of 0.5
    are monotone on these nonnegative finite intervals. Correctly rounded
    Fraction->float conversions model each distinct binary64 operation.
    Adjacent representable endpoints therefore locate the entire transition,
    rather than only sampling values inside it. Odd symmetry handles negatives.
    """
    constants = dict(F64C_INVPIO2=4603909380684499075,
                     F64C_PIO2H1=4609753056584663040,
                     F64C_PIO2H2=4500296887714185216,
                     F64C_PIO2H3=4393339057712419184)
    for name,raw in constants.items():
        assert re.search(r'^'+name+r': '+str(raw)+r'$',library,re.M), ('reduction constant',name)
    reciprocal = Fraction.from_float(value(constants['F64C_INVPIO2']))
    def quadrant(raw):
        product = Fraction.from_float(float(Fraction.from_float(value(raw))*reciprocal))
        adjusted = float(product+Fraction(1,2))
        return int(adjusted)
    body = function(library,'f64_red'); result = []
    for q,raw in enumerate(REDUCTION_BOUNDARIES):
        assert body.count('if magnitude <= '+str(raw)) == 1
        assert quadrant(raw) == q and quadrant(raw+1) == q+1, ('quadrant boundary',q,raw)
        result.append(dict(last_magnitude_bits=raw,last_quadrant=q,next_quadrant=q+1,
                           exact_rational_binary64_operations=True,monotone_interval=True))
    return result


def run(command, data=None):
    return subprocess.run(['timeout', '-k', '2s', '15s', *map(str, command)], cwd=ROOT,
                          input=data, capture_output=True, timeout=17)


def build_run(tmp, lane, prefix, io, data, compiler=None):
    src = tmp / (lane + '.sov'); src.write_text(unsafe_tasks(prefix + '\n' + io))
    image = tmp / lane
    p = run([compiler or ROOT/'compilers/linux/compiler', src, '-o', image])
    assert p.returncode == 0, (lane, 'build', p.returncode, p.stderr[-500:])
    p = run([image], data)
    assert p.returncode == 0 and len(p.stdout) == len(data)//16*24, (lane, 'execute', p.returncode, len(p.stdout), p.stderr[-500:])
    return p.stdout, dict(lane=lane, source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
                          image_sha256=hashlib.sha256(image.read_bytes()).hexdigest(), output_sha256=hashlib.sha256(p.stdout).hexdigest())


def check(cases, output, ref, baseline=None, retained=False):
    rows = {}; worst = {}; reduced_checks = 0
    for i, (op, raw) in enumerate(cases):
        actual, reduced, q = struct.unpack_from('<QQQ', output, i*24)
        x, got = value(raw), value(actual)
        name = NAMES[op]; bucket = name
        row = rows.setdefault(bucket, dict(cases=0,max_ulp=0,max_absolute_error=0.0,class_mismatches=0,over_4ulp=0))
        row['cases'] += 1
        expected = ref.get(name.removeprefix('poly_'), raw)
        if math.isnan(expected):
            assert math.isnan(got), (name, hex(raw), 'expected NaN')
            if raw & 0xfffffffffffff: assert actual == raw, (name, 'NaN payload changed', hex(raw), hex(actual))
            continue
        if baseline is not None:
            old, old_r, old_q = struct.unpack_from('<QQQ', baseline, i*24)
            assert reduced == old_r and q == old_q, (name, 'reduction changed', hex(raw))
        if math.isfinite(expected) and math.isfinite(got):
            distance = ulps(got, expected)
            error = abs(got-expected)
            row['over_4ulp'] += int(distance > 4)
            if distance > row['max_ulp']:
                row['max_ulp'] = distance
                worst[bucket] = dict(input=x.hex(),actual=got.hex(),reference=expected.hex(),ulps=distance)
            row['max_absolute_error'] = max(row['max_absolute_error'], error)
        else:
            row['class_mismatches'] += int(got != expected)
        if not math.isfinite(expected):
            assert got == expected, (name, hex(raw), got, expected)
            continue
        assert math.isfinite(got), (name, hex(raw), 'nonfinite result')
        if name in ('sin', 'cos'):
            assert ulps(got,expected) <= (4 if retained else 3), (name, hex(raw), got, expected, 'full-range trig ULP bound')
            if abs(value(reduced)) <= math.pi/4 + 2**-48 and x != 0:
                kernel = 'cos' if (q + (name == 'cos')) & 1 else 'sin'
                reduced_ref = ref.get(kernel, reduced)
                negative = (q in (1,2)) if name == 'cos' else q >= 2
                if negative: reduced_ref = -reduced_ref
                assert ulps(got,reduced_ref) <= (4 if retained else 3), (name,hex(raw),'dispatch/kernel error',q,got,reduced_ref)
                reduced_checks += 1
        else:
            limit = 4 if retained else 3
            assert ulps(got,expected) <= limit, (name,hex(raw),'ULP bound',got,expected,ulps(got,expected))
        if expected == 0 and not (retained and name == 'poly_sin'):
            assert actual == bits(expected), (name,hex(raw),'zero sign')
    return dict(rows=rows,worst=worst,dispatch_checks=reduced_checks)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--library', default='library/core/f64.sov'); ap.add_argument('--output'); args = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3)); resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    native_library = (ROOT/args.library).read_text(); retained = RETAINED.read_text()
    # Historical source mutants exercise the portable arithmetic they change.
    # Hardware kernels have their own fresh MPFR lane below.
    assert native_library.count('private f64_math_cap: 0 - 1') == 1
    library = native_library.replace('private f64_math_cap: 0 - 1','private f64_math_cap: 0',1)
    proofs = polynomial_proof(library)
    reduction_boundaries = reduction_proof(library)
    fast_exp = fast_exp_proof(library)
    small_trig = small_polynomial_proof(library)
    old = library
    for name in ('f64_exp','f64_poly_sin','f64_poly_cos'):
        old = old.replace(function(old,name),function(retained,name))
    cases = inputs(); data = b''.join(struct.pack('<QQ',op,raw) for op,raw in cases)
    io = IO.replace('CASE_COUNT',str(len(cases)))
    ref = Reference(); lanes = []; mutants = []
    try:
        with tempfile.TemporaryDirectory(prefix='sov-f64-trans-',dir=os.environ.get('TMPDIR')) as td:
            tmp = Path(td)
            baseline, meta = build_run(tmp,'retained-series',old,io,data)
            meta.update(check(cases,baseline,ref,retained=True)); lanes.append(meta)
            print('ok retained series',len(cases),'runtime-loaded cases',flush=True)
            prefix = library
            output, meta = build_run(tmp,'estrin',prefix,io,data)
            meta.update(check(cases,output,ref,baseline=baseline)); lanes.append(meta)
            print('ok Estrin',len(cases),'MPFR/dispatch checks',flush=True)
            hardware, meta = build_run(tmp,'native-fma',native_library,io,data)
            meta.update(check(cases,hardware,ref,baseline=baseline)); lanes.append(meta)
            assembly = (ROOT/'tools/fast/math_kernels.S').read_text()
            native_table = [int(word) for line in assembly.split('.Lexp2:\n',1)[1].split('.size k_exp_fma',1)[0].splitlines()
                            if line.startswith('.quad ') for word in line[6:].split(',')]
            assert native_table == ref.exp2_table(), 'native exp2 table differs from MPFR'
            print('ok native FMA',len(cases),'MPFR/dispatch checks; all 32 native table entries',flush=True)
            core = (ROOT/'tools/fast/native_core.sov').read_text()
            assert core.count('SSA_CHECK: 0') == 1
            ssa_source = tmp/'ssa-compiler.sov'
            private_core = core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1)
            for include in ('borrow_check.sov','float_narrow.sov'):
                private_core = private_core.replace('include '+include,'include '+str(ROOT/'tools/fast'/include))
            ssa_source.write_text(private_core)
            ssa_compiler = tmp/'ssa-compiler'
            p = run([ROOT/'compilers/linux/compiler',ssa_source,'-o',ssa_compiler,'--unsafe','--allow-fs'])
            assert p.returncode == 0, ('private SSA compiler',p.returncode,p.stderr[-500:])
            ssa, meta = build_run(tmp,'ssa',prefix,io,data,compiler=ssa_compiler)
            assert ssa == output and meta['image_sha256'] == lanes[1]['image_sha256'], 'SSA image/results changed'
            lanes.append(meta)
            scale_source = SCALE_REFERENCE.read_text()
            # Compare only the scaling tail, retaining the current reduction
            # and polynomial choices in both lanes.
            normal_tail = '    # Normal powers of two need no recursive scaling helper.\n'
            current_exp = function(library,'f64_exp')
            start = current_exp.index(normal_tail)
            scale_exp = current_exp[:start]+'    return f64_ldexp(s, k)\n'
            scale_library = library.replace(current_exp,scale_exp)
            scale_output,meta = build_run(tmp,'retained-exp-scaling',scale_library,io,data)
            assert scale_output == output, 'normal-scale path changed raw result bytes'
            meta['bit_exact_current'] = True; lanes.append(meta)
            reduction_source = REDUCTION_REFERENCE.read_text()
            reduction_library = library.replace(function(library,'f64_red'),function(reduction_source,'f64_red'))
            reduction_output,meta = build_run(tmp,'retained-reduction',reduction_library,io,data)
            unchanged = changed = 0
            for i,(op,raw) in enumerate(cases):
                same = op not in (2,3) or (raw & ((1<<63)-1)) <= REDUCTION_BOUNDARIES[0]
                if same:
                    assert reduction_output[i*24:i*24+24] == output[i*24:i*24+24], ('unchanged zero quadrant',op,hex(raw))
                    unchanged += 1
                else:
                    changed += reduction_output[i*24:i*24+24] != output[i*24:i*24+24]
            meta.update(zero_quadrant_and_nontrig_bit_exact=True, unchanged_cases=unchanged,
                        improved_reduction_cases=changed, historical_large_reducer_is_not_accuracy_oracle=True)
            lanes.append(meta)
            exp_reference_source = EXP_REFERENCE.read_text()
            exp_reference_library = library.replace(function(library,'f64_exp'),function(exp_reference_source,'f64_exp'))
            exp_reference_output,meta = build_run(tmp,'retained-taylor-exp',exp_reference_library,io,data)
            meta.update(check(cases,exp_reference_output,ref,baseline=baseline)); lanes.append(meta)
            small_source = SMALL_TRIG_REFERENCE.read_text()
            small_library = library
            for name in ('f64_poly_sin','f64_poly_cos'):
                current_body = function(small_library,name)
                broad_body = function(small_source,name)
                broad_start = current_body.index('    if band(r,9223372036854775807) > 4605249457297304888')
                assert current_body[broad_start:] == broad_body[broad_body.index('    if band(r,'):], 'broad fallback source changed'
                small_library = small_library.replace(current_body,broad_body,1)
            small_output,meta = build_run(tmp,'retained-broad-trig',small_library,io,data)
            meta.update(check(cases,small_output,ref,baseline=baseline))
            for i,(op,raw) in enumerate(cases):
                if op in (0,1):
                    same = (raw & ((1<<63)-1)) > 4593671619917905920
                elif op in (2,3):
                    reduced = struct.unpack_from('<Q',output,i*24+8)[0]
                    same = (reduced & ((1<<63)-1)) > 4593671619917905920
                else:
                    same = True
                if same:
                    assert output[i*24:i*24+24] == small_output[i*24:i*24+24], ('small kernel changed fallback',op,hex(raw))
            meta['outside_small_interval_bit_exact'] = True; lanes.append(meta)
            fallback_cases = [(op,bits(x)) for op in (0,1) for x in (-4.0,-2.0,-1.7,-1.0,1.0,1.7,2.0,4.0)]
            fallback_data = b''.join(struct.pack('<QQ',*item) for item in fallback_cases)
            fallback_io = IO.replace('CASE_COUNT',str(len(fallback_cases)))
            fallback_output,meta = build_run(tmp,'direct-outside-kernel-interval',library,fallback_io,fallback_data)
            series_io = fallback_io.replace('y: f64_poly_sin(x)','y: f64_series_sin(x)').replace('y: f64_poly_cos(x)','y: f64_series_cos(x)')
            series_output,_ = build_run(tmp,'direct-series-oracle',library,series_io,fallback_data)
            assert fallback_output == series_output, 'out-of-interval direct polynomial fallback changed'
            meta.update(cases=len(fallback_cases),bit_exact_series_fallback=True);lanes.append(meta)
            for name,before,after in [
                ('small-sin-sign','small_p0: f64_sub(4607182418800017408,f64_mul(small_z,4595172819793696085))','small_p0: f64_add(4607182418800017408,f64_mul(small_z,4595172819793696085))'),
                ('small-cos-sign','small_p0: f64_sub(4607182418800017408,f64_mul(small_z,4602678819172646912))','small_p0: f64_add(4607182418800017408,f64_mul(small_z,4602678819172646912))'),
                ('small-sin-power','small_z2: f64_mul(small_z,small_z)','small_z2: small_z'),
                ('small-cos-power','small_z2: f64_mul(small_z,small_z)','small_z2: small_z'),
                ('small-sin-guard','<= 4593671619917905920','<= 4605249457297304888'),
                ('small-cos-guard','<= 4593671619917905920','<= 4605249457297304888'),
                ('exp-table-entry','F64ET1:\n            return 4607281034790536564','F64ET1:\n            return 4607182418800017408'),
                ('exp-table-index','tab: f64_exp_table(band(k,31))','tab: f64_exp_table(band(k,15))'),
                ('exp-table-signed-scale','bshl(bsar(k,5),52)','bshl(bsar(k,4),52)'),
                ('reduction-zero-upper-edge','if magnitude <= 4605249457297304854','if magnitude <= 4605249457297304855'),
                ('reduction-one-upper-edge','if magnitude <= 4612488097114038737','if magnitude <= 4612488097114038738'),
                ('reduction-negative-quadrant','f64_rq: 0 - 1','f64_rq: 1'),
                ('reduction-negative-piece','r: f64_add(r,F64C_PIO2H2)','r: r'),
                ('sin-coefficient-sign','(0 - 4628199217061079723)','4628199217061079723'),
                ('cos-lost-power','cos_pair_power1: f64_mul(r2,r2)','cos_pair_power1: r2'),
                ('exp-lost-power','exp_pair_power3: f64_mul(exp_pair_power2,exp_pair_power2)','exp_pair_power3: exp_pair_power1'),
                ('sin-wrong-quadrant','if q is 1\n            return f64_poly_cos(r)','if q is 1\n            return f64_poly_sin(r)'),
                ('sin-lost-interval-fallback','if band(r,9223372036854775807) > 4605249457297304888\n        return f64_series_sin(r)',
                 'if band(r,9223372036854775807) > 9223372036854775807\n        return f64_series_sin(r)'),
                ('exp-normal-bias','return f64_mul(s,bshl(k + 1023,52))','return f64_mul(s,bshl(k + 1024,52))'),
                ('exp-normal-low-bound','if k >= 0 - 1022\n        if k <= 1023','if k >= 0 - 1074\n        if k <= 1023'),
                ('exp-normal-high-bound','if k >= 0 - 1022\n        if k <= 1023','if k >= 0 - 1022\n        if k <= 1024'),
                ('exp-lost-scaling','return f64_ldexp(s, k)','return s')]:
                target = function(library,'f64_red') if name.startswith('reduction-') else library
                if name.startswith('small-sin-'): target = function(library,'f64_poly_sin')
                if name.startswith('small-cos-'): target = function(library,'f64_poly_cos')
                assert target.count(before) == 1, name
                changed = library.replace(target,target.replace(before,after,1),1)
                try:
                    if name.startswith('reduction-'): reduction_proof(changed)
                    if name == 'sin-lost-interval-fallback':
                        fallback_bad,_ = build_run(tmp,name+'-outside',changed,fallback_io,fallback_data)
                        assert fallback_bad == fallback_output, 'out-of-interval fallback mutation detected'
                    bad, _ = build_run(tmp,name,changed,io,data)
                    check(cases,bad,ref,baseline=baseline)
                    if name.startswith('reduction-'): assert bad == output, 'raw reduction mismatch'
                except AssertionError as exc: reason = str(exc)[:300]
                else: raise AssertionError(('mutant survived',name))
                mutants.append(dict(name=name,rejected=True,reason=reason)); print('rejected',name,flush=True)
            before = '4443145680587881629'
            assert library.count(before) == 1
            try: polynomial_proof(library.replace(before,'0'))
            except AssertionError: pass
            else: raise AssertionError('degree-14 coefficient omission survived rational proof')
            mutants.append(dict(name='exp-high-coefficient-omission',rejected=True,reason='exact rational coefficient proof'))
            before = 'p3: f64_add(p2,f64_mul(r2,4564047942368979991))'
            assert library.count(before) == 1
            try: fast_exp_proof(library.replace(before,'p3: p2'))
            except AssertionError: pass
            else: raise AssertionError('degree-6 coefficient omission survived rational proof')
            mutants.append(dict(name='exp-table-high-coefficient-omission',rejected=True,reason='exact rational coefficient proof'))
            for name in ('f64_poly_sin','f64_poly_cos'):
                target = function(library,name)
                before = 'small_p2: f64_sub('
                line = next(line for line in target.splitlines() if before in line)
                changed = library.replace(target,target.replace(line,'        small_p2: 0',1),1)
                try: small_polynomial_proof(changed)
                except AssertionError: pass
                else: raise AssertionError(('small coefficient omission survived',name))
                mutants.append(dict(name=name+'-small-coefficient-omission',rejected=True,reason='exact rational coefficient proof'))
        result = dict(compiler_sha256=hashlib.sha256((ROOT/'compilers/linux/compiler').read_bytes()).hexdigest(),
                      library_sha256=hashlib.sha256(native_library.encode()).hexdigest(),portable_lane_capability=0,retained_sha256=hashlib.sha256(retained.encode()).hexdigest(),
                      scaling_reference_sha256=hashlib.sha256(scale_source.encode()).hexdigest(),
                      reduction_reference_sha256=hashlib.sha256(reduction_source.encode()).hexdigest(),reduction_boundaries=reduction_boundaries,
                      exp_reference_sha256=hashlib.sha256(exp_reference_source.encode()).hexdigest(),fast_exp_proof=fast_exp,
                      small_trig_reference_sha256=hashlib.sha256(small_source.encode()).hexdigest(),small_trig_proofs=small_trig,
                      input_sha256=hashlib.sha256(data).hexdigest(),cases_per_lane=len(cases),output_bytes_per_lane=len(output),
                      reference=dict(library='MPFR',version=ref.version,precision_bits=[256,384],rounding='nearest-even',
                                     distinct_values=len(ref.cache),precision_results_agree=True),polynomial_proofs=proofs,
                      accuracy_limits=dict(all_finite_exp_sin_cos_and_reduced_kernels_ulp=3,
                                           retained_series_ulp=4, sampled_not_correct_rounding_proof=True),
                      lanes=lanes,mutants=mutants,passed=True)
        if args.output: (ROOT/args.output).write_text(json.dumps(result,indent=2)+'\n')
        print(str(len(lanes))+'/'+str(len(lanes))+' transcendental lanes;',len(cases),'cases each;',len(mutants),'mutants rejected',flush=True)
    finally:
        ref.close()


if __name__ == '__main__': main()
