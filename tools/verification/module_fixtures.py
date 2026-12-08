"""Sibling-module ownership, visibility and information-flow controls."""

cases = []
def case(name, source, files, stdout='42\n', reject=False):
    cases.append(dict(name=name, source=source, files=files, stdout=stdout, reject=reject))

base = 'hidden:\n    return 7\npub answer:\n    return hidden() + 35\n'
case('module-two-owners', 'mod peer\nmod other\nmain:\n    print peer.answer() + other.answer() - 42\n', {'peer.sov':base, 'other.sov':base})
case('module-nested', 'mod peer\nmain:\n    print peer.answer()\n    print peer.inner.answer()\n', {'peer.sov':'mod inner\npub answer:\n    return inner.answer()\n', 'inner.sov':base}, '42\n42\n')
case('module-nested-private', 'mod peer\nmain:\n    print peer.inner.hidden()\n', {'peer.sov':'mod inner\n', 'inner.sov':base}, reject=True)
case('module-forward', 'mod peer\nmain:\n    print peer.answer()\n', {'peer.sov':'pub answer:\n    return hidden()\nhidden:\n    return 42\n'})
case('module-root-shadow', 'mod peer\nhidden:\n    return 9\nmain:\n    print peer.answer()\n', {'peer.sov':base})
case('module-hidden-global', 'mod peer\nmain:\n    print peer.value\n', {'peer.sov':'value: 42\n'}, reject=True)
case('module-public-global', 'mod peer\nmain:\n    print peer.value\n', {'peer.sov':'pub value: 42\n'})
case('module-public-text', 'mod peer\nmain:\n    print peer.answer()\n', {'peer.sov':'pub answer:\n    return "hello"\n'}, 'hello\n')
case('module-public-array', 'mod peer\nmain:\n    print peer.answer()\n', {'peer.sov':'pub answer:\n    x: array(i64,1)\n    x[0]: 42\n    return x[0]\n'})
case('module-public-generic', 'mod peer\nmain:\n    print peer.answer[i64](42)\n', {'peer.sov':'pub generic answer[T] x T:\n    return x\n'})
case('module-raw-refusal', 'mod peer\nmain:\n    print peer.answer(0)\n', {'peer.sov':'pub answer p:\n    unsafe:\n        return peek_i64(p,0)\n'}, reject=True)
case('module-pure-wrap', 'mod peer\nmain:\n    print peer.answer(40)\n', {'peer.sov':'pub answer x:\n    return wrap_add(x,2)\n'})
case('module-secret-refusal', 'mod peer\nmain:\n    secret x: 42\n    print peer.answer(x)\n', {'peer.sov':'pub answer x:\n    return x\n'}, reject=True)
case('module-secret-distinct', 'mod peer\nmod other\nmain:\n    print peer.answer()\n', {'peer.sov':'pub answer:\n    return 42\n', 'other.sov':'pub answer:\n    secret x: 9\n    return x\n'})
case('module-secret-through-argument', 'mod peer\nmain:\n    secret x: 42\n    peer.consume(x)\n', {'peer.sov':'pub consume x:\n    print x\n'}, reject=True)
case('module-local-fields', 'mod peer\nstruct Pair:\n    answer i64\nmain:\n    peer: Pair(42)\n    print peer.answer\n', {'peer.sov':base})
case('module-legacy-runtime', 'use string\nmod peer\nmain:\n    print peer.answer()\n', {'peer.sov':'use string\npub answer:\n    return 42\n'})
case('module-duplicate-import', 'mod peer\nmod peer\nmain:\n    print peer.answer()\n', {'peer.sov':base})
case('module-public-struct', 'mod peer\nmain:\n    value: peer.Pair(42)\n    print value.answer\n', {'peer.sov':'pub struct Pair:\n    answer i64\n'})
case('module-generic-two-owners', 'mod peer\nmod other\nmain:\n    print peer.answer[i64](20) + other.answer[i64](22)\n', {'peer.sov':'pub generic answer[T] x T:\n    return x\n', 'other.sov':'pub generic answer[T] x T:\n    return x\n'})
case('module-cycle', 'mod peer\nmain:\n    print 42\n', {'peer.sov':'mod other\n', 'other.sov':'mod peer\n'}, reject=True)

def fixtures():
    return [dict(group="modules", module="", trap=False, rc=0, **case) for case in cases]


def prepare_files(case, directory, module):
    target = directory / case["sibling"] if case.get("sibling") else module
    target.write_text(case["module"], encoding="utf-8")
    for name, text in case.get("files", {}).items():
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
