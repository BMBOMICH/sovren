#!/usr/bin/env python3
"""Existing-grammar range/vector/columnar/exact-decimal library controls."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import p5_values as v
v.CASES.clear()
v.GATE_SOURCE = Path(__file__)
v.GATE_SCOPE = 'Linux x86-64 checked range, binary64 three-vector, nullable i64 column and exact i64 decimal libraries'
case, body = v.case, v.main_body

def library(module, code):
    return 'use '+module+'\n'+body(code)

R='collections/checked_range'
case('range-boundaries',library(R,'a: range_checked(-128,-128,127)\nb: range_checked(127,-128,127)\nprint range_value(a)\nprint range_value(b)\nprint range_contains(a,128)'),'-128\n127\n0\n')
case('range-shift',library(R,'a: range_checked(20,0,100)\nprint range_value(range_shift(a,22))'),'42\n')
for name, expression in [('low','range_checked(-1,0,10)'),('high','range_checked(11,0,10)'),('inverted','range_checked(0,10,0)'),('shift','range_shift(range_checked(10,0,10),1)')]:
    case('range-refuse-'+name,library(R,'try\n    a: '+expression+'\nexcept e\n    print e'),'1001\n')
case('range-private',library(R,'a: CheckedRange(0,100,42)'),reject=True)
case('range-width',library(R,'a: range_checked(u8(42),0,100)'),reject=True)
case('range-overflow',library(R,'a: range_checked(9223372036854775807,0,9223372036854775807)\na: range_shift(a,1)'),trap=True)

V='collections/vector3'
case('vector-dot',library(V,'a: vec3(f64(1),f64(2),f64(3))\nb: vec3(f64(5),f64(5),f64(9))\nprint vec3_dot(a,b) is f64(42)'),'1\n')
case('vector-cross',library(V,'a: vec3(f64(1),f64(0),f64(0))\nb: vec3(f64(0),f64(1),f64(0))\nc: vec3_cross(a,b)\nprint vec3_at(c,2) is f64(1)'),'1\n')
case('vector-scale-add',library(V,'a: vec3(f64(1),f64(2),f64(3))\nb: vec3_add(a,vec3_scale(a,f64(2)))\nprint vec3_at(b,1) is f64(6)'),'1\n')
for index in (-1,3):
    case('vector-index-'+str(index),library(V,'try\n    a: vec3_at(vec3(f64(1),f64(2),f64(3)),'+str(index)+')\nexcept e\n    print e'),'1002\n')
case('vector-no-coercion',library(V,'a: vec3(1,f64(2),f64(3))'),reject=True)

C='collections/columnar'
case('column-empty',library(C,'a: column_i64(0)\nprint column_len(a)\nprint column_count(a)\nprint column_sum(a)'),'0\n0\n0\n')
case('column-nullable',library(C,'a: column_i64(4)\ncolumn_set(a,0,20)\ncolumn_set(a,3,22)\nprint column_count(a)\nprint column_sum(a)\nprint column_valid(a,1)\nb: column_compact(a)\nprint column_len(b)\nprint column_get(b,1)'),'2\n42\n0\n2\n22\n')
case('column-clear',library(C,'a: column_i64(1)\ncolumn_set(a,0,42)\ncolumn_clear(a,0)\nprint column_valid(a,0)\nprint column_sum(a)'),'0\n0\n')
case('column-null-read',library(C,'a: column_i64(1)\ntry\n    print column_get(a,0)\nexcept e\n    print e'),'1003\n')
case('column-bounds',library(C,'a: column_i64(1)\ncolumn_set(a,1,42)'),trap=True)
case('column-sum-overflow',library(C,'a: column_i64(2)\ncolumn_set(a,0,9223372036854775807)\ncolumn_set(a,1,1)\nprint column_sum(a)'),trap=True)
case('column-private',library(C,'a: I64Column(array(i64,1),array(u8,0))'),reject=True)

D='core/decimal'
case('decimal-add',library(D,'a: decimal_add(decimal(101,2),decimal(299,2))\nprint decimal_units(a)\nprint decimal_scale(a)'),'400\n2\n')
case('decimal-sub-negative',library(D,'a: decimal_sub(decimal(-101,2),decimal(299,2))\nprint decimal_units(a)'),'-400\n')
case('decimal-multiply',library(D,'a: decimal_mul(decimal(125,2),decimal(2,0))\nprint decimal_units(a)\nprint decimal_scale(a)'),'250\n2\n')
case('decimal-rescale',library(D,'a: decimal_rescale_exact(decimal(-125,2),4)\nprint decimal_units(a)\nprint decimal_units(decimal_rescale_exact(a,2))'),'-12500\n-125\n')
case('decimal-divide',library(D,'a: decimal_div_exact(decimal(4200,2),2)\nprint decimal_units(a)'),'2100\n')
for name, expression, error in [('scale','decimal(1,19)',1004),('negative-scale','decimal(1,-1)',1004),('mismatch','decimal_add(decimal(1,0),decimal(1,1))',1005),('loss','decimal_rescale_exact(decimal(125,2),1)',1006),('division-loss','decimal_div_exact(decimal(1,0),2)',1006),('division-zero','decimal_div_exact(decimal(42,0),0)',1007)]:
    case('decimal-error-'+name,library(D,'try\n    a: '+expression+'\nexcept e\n    print e'),str(error)+'\n')
case('decimal-overflow',library(D,'a: decimal_add(decimal(9223372036854775807,0),decimal(1,0))'),trap=True)
case('decimal-no-float',library(D,'a: decimal(f64(1.25),2)'),reject=True)
case('decimal-private',library(D,'a: ExactDecimal(1,100)'),reject=True)

if __name__ == '__main__':
    raise SystemExit(v.main())
