#!/usr/bin/env python3
"""Parsed generic IR and statically selected trait obligations."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import p5_values as v
v.CASES.clear();v.GATE_SOURCE=Path(__file__)
v.GATE_SCOPE='Linux x86-64 bounded generic IR specialization and static trait dispatch'
case=v.case;body=v.main_body
ID='generic identity[T] value T:\n    return value\n'
ADD='generic add[T] left T right T:\n    return left + right\n'
case('generic-identity',ID+body('print identity[u8](u8(42))'),'42\n')
case('generic-two-types',ID+body('print identity[u8](u8(42))\nprint identity[i64](41)'),'42\n41\n')
case('generic-add',ADD+body('print add[u8](u8(20),u8(22))'),'42\n')
case('generic-add-f32',ADD+body('print add[f32](f32(1.5),f32(2.5)) is f32(4.0)'),'1\n')
case('generic-constant','generic increment[T] value T:\n    return value + T(1)\n'+body('print increment[u8](u8(41))'),'42\n')
case('generic-nested',ADD+body('print add[u8](add[u8](u8(10),u8(10)),u8(22))'),'42\n')
case('generic-mismatch',ADD+body('print add[u8](20,u8(22))'),reject=True)
case('generic-overflow',ADD+body('print add[u8](u8(255),u8(1))'),trap=True)
case('generic-array',ID+body('a: array(u8,1)\na[0]: u8(42)\nb: identity[array[u8]](a)\nprint b[0]'),'42\n')
case('generic-index','generic first[T] value T:\n    return value[0]\n'+body('a: array(u8,1)\na[0]: u8(42)\nprint first[array[u8]](a)'),'42\n')
case('generic-field','struct Pair:\n    value i64\ngeneric get[T] value T:\n    return value.value\n'+body('print get[Pair](Pair(42))'),'42\n')
TRAIT='trait Addable:\n    add left Self right Self returns Self\nadd_u8 left u8 right u8:\n    return left + right\nimpl Addable for u8:\n    add add_u8\ngeneric combine[T: Addable] left T right T:\n    return T.add(left,right)\n'
case('trait-dispatch',TRAIT+body('print combine[u8](u8(20),u8(22))'),'42\n')
case('trait-missing-impl',TRAIT+body('print combine[i64](20,22)'),reject=True)
case('trait-wrong-impl',TRAIT.replace('add_u8 left u8 right u8:','add_u8 left right:')+body('print 0'),reject=True)
case('generic-secret',ID+body('secret x: 42\nprint identity[i64](x)'),reject=True)
OPTION='enum Option[T]:\n    None\n    Some T\n'
SHOW='show value Option[u8]:\n    match value:\n        None:\n            print 0\n        Some n:\n            print n\n'
case('generic-option',OPTION+SHOW+body('show(Some[u8](u8(42)))\nshow(None[u8]())'),'42\n0\n')
case('generic-option-question',OPTION+'get x:\n    if x\n        return Some[u8](u8(20))\n    return None[u8]()\nadd x:\n    n: get(x)?\n    return Some[u8](n + u8(22))\n'+SHOW+body('show(add(1))\nshow(add(0))'),'42\n0\n')
case('generic-result','enum Result[T,E]:\n    Ok T\n    Err E\nget x:\n    if x\n        return Ok[u8,i64](u8(42))\n    return Err[u8,i64](7)\npass_on x:\n    n: get(x)?\n    return Ok[u8,i64](n)\nshow value Result[u8,i64]:\n    match value:\n        Ok n:\n            print n\n        Err e:\n            print e\n'+body('show(pass_on(1))\nshow(pass_on(0))'),'42\n7\n')
case('generic-option-type-mismatch',OPTION+SHOW+body('show(Some[i64](42))'),reject=True)
case('generic-option-exhaustive',OPTION+body('v: Some[u8](u8(42))\nmatch v:\n    Some n:\n        print n'),reject=True)
case('generic-option-owned',OPTION+body('a: array(u8,1)\na[0]: u8(42)\nv: Some[array[u8]](a)\nmatch v:\n    Some bytes:\n        print bytes[0]\n    None:\n        print 0'),'42\n')
case('generic-option-map',OPTION+'generic increment[T] value Option[T]:\n    return Some[T](value? + T(1))\n'+SHOW+body('show(increment[u8](Some[u8](u8(41))))\nshow(increment[u8](None[u8]()))'),'42\n0\n')
case('generic-result-map','enum Result[T,E]:\n    Ok T\n    Err E\ngeneric increment[T] value Result[T,i64]:\n    return Ok[T,i64](value? + T(1))\nshow value Result[u8,i64]:\n    match value:\n        Ok n:\n            print n\n        Err e:\n            print e\n'+body('show(increment[u8](Ok[u8,i64](u8(41))))\nshow(increment[u8](Err[u8,i64](7)))'),'42\n7\n')

case('generic-private-field','use WT7_MODULE\ngeneric inspect[T] value T:\n    return value.value\n'+body('v: make_hidden()\nprint inspect[Hidden](v)'),reject=True)
case('generic-index-bounds','generic at[T] value T index i64:\n    return value[index]\n'+body('a: array(u8,1)\nprint at[array[u8]](a,-1)'),trap=True)
case('generic-seven-args','generic bad[T] a T b T c T d T e T f T g T:\n    return a\n'+body('print 0'),reject=True)
case('generic-no-implicit-float',ADD+body('print add[f32](f32(20),f64(22))'),reject=True)
case('generic-private-bound','use WT7_MODULE\ngeneric apply[T: HiddenTrait] a T:\n    return T.keep(a)\n'+body('print 0'),reject=True)
case('generic-schema-invalid','enum Option[T]:\n    Some T\n    None T\ngeneric get[T] value Option[T]:\n    return Some[T](value?)\n'+body('v: get[u8](Some[u8](u8(42)))'),reject=True)
THROW='trait Addable:\n    add left Self right Self returns Self\nadd_i64 left right:\n    raise left + right\n    return 0\nimpl Addable for i64:\n    add add_i64\ngeneric combine[T: Addable] left T right T:\n    return T.add(left,right)\n'
case('trait-raises',THROW+body('try\n    print combine[i64](20,22)\nexcept e\n    print e'),'42\n')
case('trait-throwing-defer',THROW+body('defer print combine[i64](20,22)'),reject=True)
GLOBAL=THROW.replace('    raise left + right','    return g').replace('trait Addable:','g: 42\ntrait Addable:')
case('trait-worker-global',GLOBAL+'worker:\n    return combine[i64](20,22)\n'+body('t: spawn(worker)\nprint join(t)'),reject=True)
v.PRIVATE_MODULE += 'private trait HiddenTrait:\n    keep value Self returns Self\n'

case('trait-exception-before-overflow',THROW.replace('return T.add(left,right)','return T.add(left,right) + T(9223372036854775807)')+body('try\n    print combine[i64](20,22)\nexcept e\n    print e'),'42\n')

case('generic-array-element','generic first[T] values array[T]:\n    return values[0]\n'+body('a: array(u8,1)\na[0]: u8(42)\nprint first[u8](a)'),'42\n')
case('generic-nested-array-element','generic first[T] values array[array[T]]:\n    return values[0][0]\n'+body('a: array(array[u8],1,array(u8,1))\na[0][0]: u8(42)\nprint first[u8](a)'),'42\n')
case('generic-iterator-identity','generic keep[T] value iter[T]:\n    return value\n'+body('a: array(u8,1)\na[0]: u8(42)\nit: keep[u8](iter(a))\nprint next(it)'),'42\n')
case('generic-array-option','enum Option[T]:\n    None\n    Some T\ngeneric first[T] values array[Option[T]]:\n    return Some[T](values[0]?)\n'+body('a: array(Option[u8],1,Some[u8](u8(42)))\nv: first[u8](a)\nmatch v:\n    Some value:\n        print value\n    None:\n        print 0'),'42\n')


case('generic-instance-bound','generic identity[T] value T:\n    return value\n'+''.join(f'struct S{i}:\n    value i64\n' for i in range(257))+body('\n'.join(f'a{i}: identity[S{i}](S{i}(42))' for i in range(257))),reject=True)

case('trait-async-target-rejected',TRAIT.replace('add_u8 left u8 right u8:', 'async add_u8 left u8 right u8:')+body('print combine[u8](u8(20),u8(22))'),reject=True)
case('reserved-generic-enum','enum u8[T]:\n    Nothing\n'+body('print 1'),reject=True)
case('reserved-generic-variant','enum Maybe[T]:\n    u8 T\n'+body('print 1'),reject=True)

if __name__=='__main__':
 raise SystemExit(v.main())
