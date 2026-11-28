/* Direct invocation state and source-bound native kernel entries. */
#include <stdint.h>
typedef uint64_t U;
typedef int64_t S;
enum {
LG_BASE=0,
LG_HDR=1,
LG_alias_pairs=2,
LG_all=3,
LG_ar_cnt=4,
LG_ar_names=5,
LG_bare_mode=6,
LG_bd_s=7,
LG_bd_slen=8,
LG_be=9,
LG_bi=10,
LG_bj=11,
LG_bk=12,
LG_block_fixup_high=13,
LG_bodies=14,
LG_body_lns=15,
LG_br=16,
LG_br_at=17,
LG_br_depth=18,
LG_br_id=19,
LG_br_pv=20,
LG_br_st=21,
LG_bs=22,
LG_bt_cap=23,
LG_bt_ci=24,
LG_bt_col=25,
LG_bt_eq=26,
LG_bt_ind=27,
LG_bt_m=28,
LG_bt_n=29,
LG_bt_ok=30,
LG_bt_sh=31,
LG_bt_tab=32,
LG_bt_tr=33,
LG_bw=34,
LG_bw_empty=35,
LG_bx=36,
LG_bxs_ix=37,
LG_bxs_r=38,
LG_bxs_si=39,
LG_bxs_st=40,
LG_c0_tbl=41,
LG_ca_nid=42,
LG_ca_ntab=43,
LG_ca_tab=44,
LG_can_used=45,
LG_casc_ret=46,
LG_cb_tbl=47,
LG_cd_at=48,
LG_cemt=49,
LG_cn_cap=50,
LG_cn_dstk=51,
LG_cn_idx=52,
LG_cn_ln=53,
LG_cn_ptr=54,
LG_cn_tbl=55,
LG_cnms=56,
LG_cp_bid=57,
LG_cp_bid0=58,
LG_cp_dep0=59,
LG_cp_gen=60,
LG_cp_gen0=61,
LG_cp_kill=62,
LG_cp_ln=63,
LG_cp_nm=64,
LG_cp_ok=65,
LG_cp_pend_kill=66,
LG_cp_txt=67,
LG_cut_arena=68,
LG_cut_cap=69,
LG_cut_used=70,
LG_cval=71,
LG_cvls=72,
LG_dbg_active=73,
LG_dbg_collect=74,
LG_dbg_lns=75,
LG_dbg_mode=76,
LG_dbg_pcs=77,
LG_dbg_tops=78,
LG_dce_tbl=79,
LG_del_names=80,
LG_del_target=81,
LG_del_targets=82,
LG_did_stos=83,
LG_dm_a=84,
LG_dm_m=85,
LG_dm_s=86,
LG_dp_e_hit=87,
LG_ds_ok=88,
LG_entry_idx=89,
LG_entry_nm=90,
LG_entry_start=91,
LG_err_count=92,
LG_err_line=93,
LG_esp_buf=94,
LG_esp_kind=95,
LG_ex_depth=96,
LG_exec_mode=97,
LG_fib_drop=98,
LG_fib_nm=99,
LG_flat_mode=100,
LG_flat_tbl=101,
LG_floc_a=102,
LG_floc_b=103,
LG_floc_c=104,
LG_floc_cap=105,
LG_floc_ce=106,
LG_floc_ep=107,
LG_floc_epoch=108,
LG_floc_ln=109,
LG_fmt_mode=110,
LG_fn_ht=111,
LG_fn_htcap=112,
LG_fn_hti=113,
LG_fn_locs=114,
LG_fn_lord=115,
LG_fn_names=116,
LG_fn_offs=117,
LG_fn_save_n=118,
LG_fn_sync_hi=119,
LG_fold_ok=120,
LG_fsem_cah=121,
LG_fsem_cap=122,
LG_fsem_key=123,
LG_fsem_tgt=124,
LG_fsem_val=125,
LG_fw_on=126,
LG_fw_pos=127,
LG_fx_ac=128,
LG_fx_al=129,
LG_fx_ar=130,
LG_fx_at=131,
LG_fx_loads=132,
LG_fx_pk=133,
LG_fx_rmode=134,
LG_fx_scan_out=135,
LG_fx_scan_sln=136,
LG_fx_strict=137,
LG_fx_vars=138,
LG_fx_wr=139,
LG_fxl_r=140,
LG_fxl_t=141,
LG_gcap=142,
LG_gh=143,
LG_glob_names=144,
LG_gn_cap=145,
LG_gn_idx=146,
LG_gn_ln=147,
LG_gn_tbl=148,
LG_had_err=149,
LG_has_vm=150,
LG_ik_nm_kid=151,
LG_ik_nm_ptr=152,
LG_il_tbl=153,
LG_ilt_cap=154,
LG_ilt_idx=155,
LG_ilt_ln=156,
LG_ilt_ptr=157,
LG_ilt_tbl=158,
LG_im_names=159,
LG_im_skip=160,
LG_imap_f=161,
LG_imap_t=162,
LG_in_entry_now=163,
LG_inl2_bodies=164,
LG_inl2_gcap=165,
LG_inl2_gh=166,
LG_inl2_lbuf=167,
LG_inl2_lc=168,
LG_inl2_lfd=169,
LG_inl2_lnb=170,
LG_inl2_lnl=171,
LG_inl2_lns=172,
LG_inl2_names=173,
LG_inl2_out=174,
LG_inl2_params=175,
LG_inl2_sln=176,
LG_inl_ctr=177,
LG_inl_depth=178,
LG_inl_dpm=179,
LG_inl_es=180,
LG_inl_set=181,
LG_intern_count=182,
LG_intern_ht=183,
LG_intern_slots=184,
LG_iota_lim=185,
LG_iota_ptr=186,
LG_kcnt=187,
LG_kern_mode=188,
LG_kg_tbl=189,
LG_kid__sov_bzero=190,
LG_kid__sov_find_text=191,
LG_kid__sov_list_add=192,
LG_kid__sov_list_get=193,
LG_kid__sov_list_len=194,
LG_kid__sov_list_new=195,
LG_kid__sov_list_set=196,
LG_kid__sov_memcpy=197,
LG_kid__sov_starts_with=198,
LG_kid__sov_str_eq=199,
LG_kid__sov_strcat=200,
LG_kid__sov_strlen=201,
LG_kid__sov_substring=202,
LG_kid__sov_trim=203,
LG_kid_add_rax_rcx=204,
LG_kid_addp=205,
LG_kid_addr_of=206,
LG_kid_as=207,
LG_kid_blank=208,
LG_kid_bt_prep=209,
LG_kid_case=210,
LG_kid_cat=211,
LG_kid_cfind1=212,
LG_kid_cfind1n=213,
LG_kid_cfunc=214,
LG_kid_ch=215,
LG_kid_cmp_rax_rcx=216,
LG_kid_const=217,
LG_kid_cut=218,
LG_kid_cx_info=219,
LG_kid_digitb=220,
LG_kid_dir_of=221,
LG_kid_do=222,
LG_kid_doforever=223,
LG_kid_else=224,
LG_kid_emit=225,
LG_kid_emit2=226,
LG_kid_emit3=227,
LG_kid_emit4=228,
LG_kid_emit8=229,
LG_kid_emit_peek_rax=230,
LG_kid_except=231,
LG_kid_expr_atom=232,
LG_kid_f64_add=233,
LG_kid_f64_cmp=234,
LG_kid_f64_div=235,
LG_kid_f64_from_frac=236,
LG_kid_f64_from_i64=237,
LG_kid_f64_mul=238,
LG_kid_f64_sqrt=239,
LG_kid_f64_sub=240,
LG_kid_f64_to_i64=241,
LG_kid_find_col=242,
LG_kid_find_col_q=243,
LG_kid_find_sep_do=244,
LG_kid_fl_span_count=245,
LG_kid_fl_span_newt=246,
LG_kid_fl_span_tally=247,
LG_kid_fn_addr=248,
LG_kid_forever=249,
LG_kid_here=250,
LG_kid_ht=251,
LG_kid_if=252,
LG_kid_ifnot=253,
LG_kid_immutable=254,
LG_kid_imul_rax_rcx=255,
LG_kid_indent_of=256,
LG_kid_intern=257,
LG_kid_intern_fast=258,
LG_kid_intern_kid=259,
LG_kid_is_imm=260,
LG_kid_jae=261,
LG_kid_jb=262,
LG_kid_jg=263,
LG_kid_jge=264,
LG_kid_jl=265,
LG_kid_jle=266,
LG_kid_jmp=267,
LG_kid_jne=268,
LG_kid_jnz=269,
LG_kid_join=270,
LG_kid_jz=271,
LG_kid_kfnaddr=272,
LG_kid_kglob=273,
LG_kid_kgrel=274,
LG_kid_krel=275,
LG_kid_lb_words=276,
LG_kid_leave=277,
LG_kid_length=278,
LG_kid_letter=279,
LG_kid_lines_of_fast=280,
LG_kid_list_reuse=281,
LG_kid_long=282,
LG_kid_look=283,
LG_kid_lsh_find=284,
LG_kid_lsha2=285,
LG_kid_lshf2=286,
LG_kid_mov_rax_rcx=287,
LG_kid_mov_rax_rdi=288,
LG_kid_mov_rax_rsi=289,
LG_kid_mov_rcx_rax=290,
LG_kid_mov_rcx_rdx=291,
LG_kid_mov_rcx_rsi=292,
LG_kid_mov_rdi_rax=293,
LG_kid_mov_rsi_rax=294,
LG_kid_name_ok=295,
LG_kid_next_evt=296,
LG_kid_nhash=297,
LG_kid_nl_count_lines=298,
LG_kid_not=299,
LG_kid_oc_here=300,
LG_kid_ocget=301,
LG_kid_ocgrow=302,
LG_kid_ocput=303,
LG_kid_ocset=304,
LG_kid_of=305,
LG_kid_opadd=306,
LG_kid_opband=307,
LG_kid_opbor=308,
LG_kid_opbsar=309,
LG_kid_opbshl=310,
LG_kid_opbshr=311,
LG_kid_opbxor=312,
LG_kid_opdiv=313,
LG_kid_opeq=314,
LG_kid_opge=315,
LG_kid_opgt=316,
LG_kid_ople=317,
LG_kid_oplt=318,
LG_kid_opmod=319,
LG_kid_opmul=320,
LG_kid_opne=321,
LG_kid_opsub=322,
LG_kid_opwadd=323,
LG_kid_opwmul=324,
LG_kid_opwsub=325,
LG_kid_patch=326,
LG_kid_peb=327,
LG_kid_peek_byte=328,
LG_kid_peek_i64=329,
LG_kid_per=330,
LG_kid_pkb=331,
LG_kid_pkr=332,
LG_kid_plain_name=333,
LG_kid_poke4=334,
LG_kid_poke8=335,
LG_kid_poke_byte=336,
LG_kid_poke_i64=337,
LG_kid_pool=338,
LG_kid_poolcap=339,
LG_kid_pop_rax=340,
LG_kid_pop_rcx=341,
LG_kid_print=342,
LG_kid_private=343,
LG_kid_ptr=344,
LG_kid_pu_find_use=345,
LG_kid_push_rax=346,
LG_kid_raise=347,
LG_kid_rax_imm=348,
LG_kid_ready=349,
LG_kid_reg_slot=350,
LG_kid_repeat=351,
LG_kid_ret=352,
LG_kid_return=353,
LG_kid_rexx=354,
LG_kid_rpx_nonspace=355,
LG_kid_same=356,
LG_kid_set_h=357,
LG_kid_sg_bare=358,
LG_kid_sg_cat2=359,
LG_kid_sg_cat3=360,
LG_kid_sg_cat4=361,
LG_kid_sg_cat5=362,
LG_kid_sg_cat6=363,
LG_kid_sg_cut_at=364,
LG_kid_sg_ind=365,
LG_kid_sg_marks=366,
LG_kid_sg_match=367,
LG_kid_sg_match_n=368,
LG_kid_sg_plain=369,
LG_kid_sg_sqok=370,
LG_kid_sg_thresh=371,
LG_kid_sg_word=372,
LG_kid_sibx=373,
LG_kid_slots=374,
LG_kid_sovcall=375,
LG_kid_sp_has_include=376,
LG_kid_sp_hinc_lim=377,
LG_kid_spawn=378,
LG_kid_spawn_emit=379,
LG_kid_split_args=380,
LG_kid_starts=381,
LG_kid_stop=382,
LG_kid_strcat=383,
LG_kid_strip=384,
LG_kid_strip_span=385,
LG_kid_sub=386,
LG_kid_sub_rax_rcx=387,
LG_kid_switch=388,
LG_kid_sysc_raw=389,
LG_kid_syscall=390,
LG_kid_test_rax=391,
LG_kid_text=392,
LG_kid_thread_create=393,
LG_kid_thread_wait=394,
LG_kid_thread_wake=395,
LG_kid_trim=396,
LG_kid_try=397,
LG_kid_unesc=398,
LG_kid_unquote=399,
LG_kid_use=400,
LG_kid_wasm=401,
LG_kid_while=402,
LG_kid_wipe=403,
LG_kid_word_id=404,
LG_kid_wordchar=405,
LG_kid_wrap_add=406,
LG_kid_wrap_mul=407,
LG_kid_wrap_sub=408,
LG_kid_xor_rax=409,
LG_kn=410,
LG_kv=411,
LG_lb_tbl=412,
LG_lc_tbl=413,
LG_leaf8=414,
LG_letter_tab=415,
LG_lex_txt=416,
LG_lf_tbl=417,
LG_lh_gen=418,
LG_lh_mask=419,
LG_lh_slots=420,
LG_lh_srclen=421,
LG_lh_tab=422,
LG_lh_tgs=423,
LG_licm_out=424,
LG_licm_sln=425,
LG_locals=426,
LG_lord_fcnt=427,
LG_lower_closure_allowed=428,
LG_lower_closure_checked=429,
LG_lower_main_allowed=430,
LG_lower_main_checked=431,
LG_main_params_n=432,
LG_ml_abort=433,
LG_ml_set=434,
LG_mlc_fi=435,
LG_mlc_ind=436,
LG_mlc_kind=437,
LG_mlc_lhs=438,
LG_mlc_ls=439,
LG_mlc_m=440,
LG_mlc_tab=441,
LG_mlc_tn=442,
LG_mlc_txt=443,
LG_mlt_cap=444,
LG_mlt_idx=445,
LG_mlt_ln=446,
LG_mlt_ptr=447,
LG_mlt_tbl=448,
LG_mmap_sz=449,
LG_mq_ind=450,
LG_mq_kind=451,
LG_mq_lhs=452,
LG_mq_ls=453,
LG_mq_ps=454,
LG_mq_txt=455,
LG_names=456,
LG_nat_gate=457,
LG_need_priv=458,
LG_nl_ind=459,
LG_nl_s=460,
LG_nmt_cap=461,
LG_nmt_idx=462,
LG_nmt_ln=463,
LG_nmt_ptr=464,
LG_nmt_tbl=465,
LG_no_frame=466,
LG_non_buf=467,
LG_non_cap=468,
LG_oc=469,
LG_oc_cap=470,
LG_oc_n=471,
LG_ocd=472,
LG_opt_dce=473,
LG_opt_fastfp=474,
LG_opt_imm=475,
LG_opt_nochk=476,
LG_opt_peep=477,
LG_opt_tiny=478,
LG_pad_ver=479,
LG_par_again=480,
LG_par_base0=481,
LG_par_bk_im=482,
LG_par_bk_kn=483,
LG_par_bk_kv=484,
LG_par_bk_set=485,
LG_par_bk_stos=486,
LG_par_br0=487,
LG_par_cfn=488,
LG_par_child=489,
LG_par_do=490,
LG_par_err=491,
LG_par_flor_pre=492,
LG_par_fn0=493,
LG_par_h0a=494,
LG_par_hi2=495,
LG_par_kb=496,
LG_par_kill=497,
LG_par_late=498,
LG_par_live=499,
LG_par_mg_app=500,
LG_par_nbr=501,
LG_par_pat0=502,
LG_par_ph=503,
LG_par_pid0=504,
LG_par_pool=505,
LG_par_rb_fn=506,
LG_par_rb_pat=507,
LG_par_rb_set=508,
LG_par_rb_sf=509,
LG_par_redo_from=510,
LG_par_sf0=511,
LG_par_sh=512,
LG_par_si=513,
LG_par_sk=514,
LG_par_sp=515,
LG_par_sv_im=516,
LG_par_sv_kn=517,
LG_par_sv_kv=518,
LG_par_sv_stos=519,
LG_params=520,
LG_parm_cfn=521,
LG_parm_off=522,
LG_parm_pat=523,
LG_patch_at=524,
LG_patch_kid=525,
LG_patch_kind=526,
LG_patch_line=527,
LG_patch_val=528,
LG_pd_cap=529,
LG_pd_force=530,
LG_pd_key=531,
LG_pd_lib=532,
LG_pd_mark=533,
LG_pd_nd=534,
LG_pd_nm=535,
LG_pd_off=536,
LG_pd_pu=537,
LG_pd_pz=538,
LG_pd_r1=539,
LG_pd_r3=540,
LG_pd_r4=541,
LG_pd_r5=542,
LG_pd_rcap=543,
LG_pd_report=544,
LG_pd_rkey=545,
LG_pd_rt=546,
LG_pd_ui=547,
LG_pd_uk=548,
LG_pd_ul=549,
LG_pd_ull=550,
LG_pd_umsk=551,
LG_pd_usp=552,
LG_pd_ut=553,
LG_pd_val=554,
LG_pd_wt=555,
LG_pd_xtra=556,
LG_pe_10p=557,
LG_pe_11p=558,
LG_pe_ok=559,
LG_pk_g=560,
LG_pk_t=561,
LG_pk_x=562,
LG_pm_bits=563,
LG_pm_blen=564,
LG_pm_blob=565,
LG_pm_br=566,
LG_pm_brs=567,
LG_pm_cb_br=568,
LG_pm_cb_fn=569,
LG_pm_cb_pat=570,
LG_pm_cfn_prev=571,
LG_pm_cursor=572,
LG_pm_dbgc=573,
LG_pm_es=574,
LG_pm_ha=575,
LG_pm_hb=576,
LG_pm_hs=577,
LG_pm_hx=578,
LG_pm_kn_touched=579,
LG_pm_nbr=580,
LG_pm_nev=581,
LG_pm_nfn=582,
LG_pm_np=583,
LG_pm_npat=584,
LG_pm_nsf=585,
LG_pm_p0=586,
LG_pm_pev=587,
LG_pm_pfns=588,
LG_pm_ppat=589,
LG_pm_ppl=590,
LG_pm_pps=591,
LG_pm_ppv=592,
LG_pm_probe=593,
LG_pm_ptf=594,
LG_pm_rfrom=595,
LG_pm_rval=596,
LG_pm_sam2=597,
LG_pm_samp=598,
LG_pm_sc=599,
LG_pm_sf=600,
LG_pm_t0=601,
LG_pm_t1=602,
LG_pm_t2=603,
LG_pm_tb=604,
LG_pm_vv=605,
LG_pm_wc=606,
LG_pn_bad=607,
LG_pro_at=608,
LG_prof_alloc_bytes=609,
LG_prof_allocations=610,
LG_prof_buf=611,
LG_prof_bytes_copied=612,
LG_prof_bytes_scanned=613,
LG_prof_codegen=614,
LG_prof_counter_active=615,
LG_prof_fallbacks=616,
LG_prof_functions=617,
LG_prof_hash_probes=618,
LG_prof_input_bytes=619,
LG_prof_last=620,
LG_prof_mark_n=621,
LG_prof_marks=622,
LG_prof_mode=623,
LG_prof_t0=624,
LG_push_live=625,
LG_raw_blob_path=626,
LG_raw_shape=627,
LG_raw_shape_n=628,
LG_raw_templates_enabled=629,
LG_rax_small=630,
LG_rel_at=631,
LG_ret_par=632,
LG_run_mode=633,
LG_saw_str=634,
LG_sb_tbl=635,
LG_sbss_sizes=636,
LG_sc_dx=637,
LG_sel_a=638,
LG_sel_axx=639,
LG_sel_b=640,
LG_sel_bxx=641,
LG_sel_c=642,
LG_sel_cc=643,
LG_sel_d=644,
LG_sel_ka=645,
LG_sel_kb=646,
LG_sel_opl=647,
LG_self_dir=648,
LG_sf_aex=649,
LG_sf_ak=650,
LG_sf_al3=651,
LG_sf_anm=652,
LG_sf_asl=653,
LG_sf_av=654,
LG_sf_bk=655,
LG_sf_bnm=656,
LG_sf_bsl=657,
LG_sf_bv=658,
LG_sf_cap=659,
LG_sf_cc=660,
LG_sf_dnm=661,
LG_sf_dv=662,
LG_sf_idx=663,
LG_sf_ln=664,
LG_sf_ptr=665,
LG_sf_tbl=666,
LG_sg_pu_ls=667,
LG_sg_pu_txt=668,
LG_sg_tbl=669,
LG_sglob_names=670,
LG_sgt_cap=671,
LG_sgt_idx=672,
LG_sgt_ln=673,
LG_sgt_ptr=674,
LG_sgt_tbl=675,
LG_si_args=676,
LG_si_oprs=677,
LG_si_ops=678,
LG_sig_epoch=679,
LG_sig_seen=680,
LG_sk_dep=681,
LG_sk_ind=682,
LG_sk_pos=683,
LG_sk_sin=684,
LG_sk_stx=685,
LG_sk_to=686,
LG_sk_txt=687,
LG_skip_al=688,
LG_sln_n=689,
LG_snap_a=690,
LG_snap_m=691,
LG_so_nm=692,
LG_so_sl=693,
LG_sp_shi=694,
LG_sp_slo=695,
LG_sp_tdepth=696,
LG_sq_acc=697,
LG_sq_first=698,
LG_sq_name=699,
LG_src_base=700,
LG_src_name=701,
LG_st_tbl=702,
LG_stmt_lns=703,
LG_str_fns=704,
LG_str_keys=705,
LG_str_pos=706,
LG_str_vars=707,
LG_strb=708,
LG_svt_cap=709,
LG_svt_idx=710,
LG_svt_ln=711,
LG_svt_ptr=712,
LG_svt_tbl=713,
LG_sx_dbg_n=714,
LG_sx_dbg_txt=715,
LG_sxe_compact=716,
LG_sxe_mode=717,
LG_sxe_nosys=718,
LG_syntax_body_ir=719,
LG_syntax_decline_rc=720,
LG_syntax_declines=721,
LG_syntax_mode=722,
LG_syntax_native_trees=723,
LG_syntax_nodes=724,
LG_syntax_statement_native_trees=725,
LG_syntax_statement_nodes=726,
LG_syntax_statement_trees=727,
LG_syntax_stmt_line=728,
LG_syntax_stmt_role=729,
LG_syntax_stmt_roots=730,
LG_syntax_stmt_tree=731,
LG_syntax_trees=732,
LG_syntax_type=733,
LG_sys_num_wide=734,
LG_task_lns=735,
LG_task_user=736,
LG_tco_entry=737,
LG_tco_nm=738,
LG_tco_ps=739,
LG_thin_main=740,
LG_tk_buf=741,
LG_tk_cap=742,
LG_tk_dump=743,
LG_tk_lct=744,
LG_tk_lfl=745,
LG_tk_lin=746,
LG_tk_lin0=747,
LG_tk_lsa=748,
LG_tk_n=749,
LG_tk_run=750,
LG_tk_vfy=751,
LG_tops=752,
LG_tops_lns=753,
LG_tops_users=754,
LG_tsc_args=755,
LG_tsc_opr=756,
LG_tsc_ops=757,
LG_tw_x=758,
LG_u_bare_total=759,
LG_u_listing=760,
LG_unsafe_mode=761,
LG_used_al=762,
LG_used_eq=763,
LG_used_libs=764,
LG_used_pi=765,
LG_used_pr=766,
LG_used_sl=767,
LG_used_tr=768,
LG_val_dead=769,
LG_walk_hi=770,
LG_walk_lo=771,
LG_walk_nm=772,
LG_want_args=773,
LG_wbuf=774,
LG_wid_buf=775,
LG_wid_hp=776,
LG_wid_hv=777,
LG_wid_last_r=778,
LG_wid_last_s=779,
LG_zz_g2v=780,
LG_zzlog=781,
LG_zzlog_s=782,
LC__sov_alloc=783,
LC__sov_atoi=784,
LC__sov_base_scan=785,
LC__sov_buf_len=786,
LC__sov_buf_new=787,
LC__sov_buf_u8=788,
LC__sov_byte_at=789,
LC__sov_bzero=790,
LC__sov_c0_parse=791,
LC__sov_chmod=792,
LC__sov_close=793,
LC__sov_collect_body=794,
LC__sov_dce=795,
LC__sov_dce_litter=796,
LC__sov_dce_stores=797,
LC__sov_find_text=798,
LC__sov_flat_pass=799,
LC__sov_free=800,
LC__sov_heap_alloc=801,
LC__sov_inl2_scan=802,
LC__sov_licm_scan=803,
LC__sov_list_add=804,
LC__sov_list_get=805,
LC__sov_list_len=806,
LC__sov_list_new=807,
LC__sov_list_set=808,
LC__sov_lord_build2=809,
LC__sov_lseek=810,
LC__sov_mem_copy=811,
LC__sov_memcpy=812,
LC__sov_open=813,
LC__sov_print=814,
LC__sov_read=815,
LC__sov_set_byte=816,
LC__sov_st_build=817,
LC__sov_starts_with=818,
LC__sov_stmt=819,
LC__sov_str_eq=820,
LC__sov_strcat=821,
LC__sov_strlen=822,
LC__sov_substring=823,
LC__sov_trim=824,
LC__sov_write_n=825,
LC_c0_tbl_init=826,
LC_call_args=827,
LC_cb_tbl_init=828,
LC_ceval=829,
LC_compiler_arena_enable=830,
LC_dce_tbl_init=831,
LC_file_exists=832,
LC_file_write_all=833,
LC_flat_tbl_init=834,
LC_front_scan=835,
LC_il_tbl_init=836,
LC_kg_tbl_init=837,
LC_kgrow_ht=838,
LC_lb_tbl_init=839,
LC_lc_tbl_init=840,
LC_lf_tbl_init=841,
LC_list_find=842,
LC_lower_closure_source_valid=843,
LC_lower_native_info=844,
LC_lower_print=845,
LC_lower_print_text=846,
LC_nt_will_twin=847,
LC_rt_baked_text=848,
LC_sb_tbl_init=849,
LC_sg_plain=850,
LC_sg_psub=851,
LC_sg_tbl_init=852,
LC_sp_pu_lines=853,
LC_st_tbl_init=854,
LC_str_cat=855,
LC_str_chr=856,
LC_syntax_block_end=857,
LC_syntax_call_bin=858,
LC_syntax_call_operand=859,
LC_syntax_call_text=860,
LC_syntax_fast_assignment=861,
LC_syntax_fuse=862,
LC_syntax_fx_emit_child=863,
LC_syntax_fx_leaf=864,
LC_syntax_fx_ok_child=865,
LC_syntax_fx_parse=866,
LC_syntax_loop_fuse=867,
LC_syntax_operand=868,
LC_syntax_prepare_statements=869,
LC_syntax_reset_slabs=870,
LC_syntax_select_statement=871,
LC_syntax_set_loop_tree=872,
LC_syntax_stmt_expr=873,
LC_syntax_stmt_fuse=874,
LC_syntax_stmt_lower=875,
LC_syntax_try=876,
LC_sys_exec=877,
LC_sys_exit=878,
LC_sys_fork=879,
LC_sys_wait=880,
LC_try_native_body=881,
LC_try_opt_while=882,
LC_u_scan_wide=883,
LS_0=884,
LS_1=885,
LS_2=886,
LS_3=887,
LS_4=888,
LS_5=889,
LS_6=890,
LS_7=891,
LS_8=892,
LS_9=893,
LS_10=894,
LS_11=895,
LS_12=896,
LS_13=897,
LS_14=898,
LS_15=899,
LS_16=900,
LS_17=901,
LS_18=902,
LS_19=903,
LS_20=904,
LS_21=905,
LS_22=906,
LS_23=907,
LS_24=908,
LS_25=909,
LS_26=910,
LS_27=911,
LS_28=912,
LS_29=913,
LS_30=914,
LS_31=915,
LS_32=916,
LS_33=917,
LS_34=918,
LS_35=919,
LS_36=920,
LS_37=921,
LS_38=922,
LS_39=923,
LS_40=924,
LS_41=925,
LS_42=926,
LS_43=927,
LS_44=928,
LS_45=929,
LS_46=930,
LS_47=931,
LS_48=932,
LS_49=933,
LS_50=934,
LS_51=935,
LS_52=936,
LS_53=937,
LS_54=938,
LS_55=939,
LS_56=940,
LS_57=941,
LS_58=942,
LS_59=943,
LS_60=944,
LS_61=945,
LS_62=946,
LS_63=947,
LS_64=948,
LS_65=949,
LS_66=950,
LS_67=951,
LS_68=952,
LS_69=953,
LS_70=954,
LS_71=955,
LS_72=956,
LS_73=957,
LS_74=958,
LS_75=959,
LS_76=960,
LS_77=961,
LS_78=962,
LS_79=963,
LS_80=964,
LS_81=965,
LS_82=966,
LS_83=967,
LS_84=968,
LS_85=969,
LS_86=970,
LS_87=971,
LS_88=972,
LS_89=973,
LS_90=974,
LS_91=975,
LS_92=976,
LS_93=977,
LS_94=978,
LS_95=979,
LS_96=980,
LS_97=981,
LS_98=982,
LS_99=983,
LS_100=984,
LS_101=985,
LS_102=986,
LS_103=987,
LS_104=988,
LS_105=989,
LS_106=990,
LS_107=991,
LS_108=992,
LS_109=993,
LS_110=994,
LS_111=995,
LS_112=996,
LS_113=997,
LS_114=998,
LS_115=999,
LS_116=1000,
LS_117=1001,
LS_118=1002,
LS_119=1003,
LS_120=1004,
LS_121=1005,
LS_122=1006,
LS_123=1007,
LS_124=1008,
LS_125=1009,
LS_126=1010,
LS_127=1011,
LS_128=1012,
LS_129=1013,
LS_130=1014,
LS_131=1015,
LS_132=1016,
LS_133=1017,
LS_134=1018,
LS_135=1019,
LS_136=1020,
LS_137=1021,
LS_138=1022,
LS_139=1023,
LS_140=1024,
LS_141=1025,
LS_142=1026,
LS_143=1027,
LS_144=1028,
LS_145=1029,
LS_146=1030,
LS_147=1031,
LS_148=1032,
LS_149=1033,
LS_150=1034,
LS_151=1035,
LS_152=1036,
LS_153=1037,
LS_154=1038,
LS_155=1039,
LS_156=1040,
LS_157=1041,
LS_158=1042,
LS_159=1043,
LS_160=1044,
LS_161=1045,
LS_162=1046,
LS_163=1047,
LS_164=1048,
LS_165=1049,
LS_166=1050,
LS_167=1051,
LS_168=1052,
LS_169=1053,
LS_170=1054,
LS_171=1055,
LS_172=1056,
LS_173=1057,
LS_174=1058,
LS_175=1059,
LS_176=1060,
LS_177=1061,
LS_178=1062,
LS_179=1063,
LS_180=1064,
LS_181=1065,
LS_182=1066,
LS_183=1067,
LS_184=1068,
LS_185=1069,
LS_186=1070,
LS_187=1071,
LS_188=1072,
LS_189=1073,
LS_190=1074,
LS_191=1075,
LS_192=1076,
LS_193=1077,
LS_194=1078,
LS_195=1079,
LS_196=1080,
LS_197=1081,
LS_198=1082,
LS_199=1083,
LS_200=1084,
LS_201=1085,
LS_202=1086,
LS_203=1087,
LS_204=1088,
LS_205=1089,
LS_206=1090,
LS_207=1091,
LS_208=1092,
LS_209=1093,
LS_210=1094,
LS_211=1095,
LS_212=1096,
LS_213=1097,
LS_214=1098,
LS_215=1099,
LS_216=1100,
LS_217=1101,
LS_218=1102,
LS_219=1103,
LS_220=1104,
LS_221=1105,
LS_222=1106,
LS_223=1107,
LS_224=1108,
LS_225=1109,
LS_226=1110,
LS_227=1111,
LS_228=1112,
LS_229=1113,
LS_230=1114,
LS_231=1115,
LS_232=1116,
LS_233=1117,
LS_234=1118,
LS_235=1119,
LS_236=1120,
LS_237=1121,
LS_238=1122,
LS_239=1123,
LS_240=1124,
LS_241=1125,
LS_242=1126,
LS_243=1127,
LS_244=1128,
LS_245=1129,
LS_246=1130,
LS_247=1131,
LS_248=1132,
LS_249=1133,
LS_250=1134,
LS_251=1135,
LS_252=1136,
LS_253=1137,
LS_254=1138,
LS_255=1139,
LS_256=1140,
LS_257=1141,
LS_258=1142,
LS_259=1143,
LS_260=1144,
LS_261=1145,
LS_262=1146,
LS_263=1147,
LS_264=1148,
LS_265=1149,
LS_266=1150,
LS_267=1151,
LS_268=1152,
LS_269=1153,
LS_270=1154,
LS_271=1155,
LS_272=1156,
LS_273=1157,
LS_274=1158,
LS_275=1159,
LS_276=1160,
LS_277=1161,
LS_278=1162,
LS_279=1163,
LS_280=1164,
LS_281=1165,
LS_282=1166,
LS_283=1167,
LS_284=1168,
LS_285=1169,
LS_286=1170,
LS_287=1171,
LS_288=1172,
LS_289=1173,
LS_290=1174,
LS_291=1175,
LS_292=1176,
LS_293=1177,
LS_294=1178,
LS_295=1179,
LS_296=1180,
LS_297=1181,
LS_298=1182,
LS_299=1183,
LS_300=1184,
LS_301=1185,
LS_302=1186,
LS_303=1187,
LS_304=1188,
LS_305=1189,
LS_306=1190,
LS_307=1191,
LS_308=1192,
LS_309=1193,
LS_310=1194,
LS_311=1195,
LS_312=1196,
LS_313=1197,
LS_314=1198,
LS_315=1199,
LS_316=1200,
LS_317=1201,
LS_318=1202,
LS_319=1203,
LS_320=1204,
LS_321=1205,
LS_322=1206,
LS_323=1207,
LS_324=1208,
LS_325=1209,
LS_326=1210,
LS_327=1211,
LS_328=1212,
LS_329=1213,
LS_330=1214,
LS_331=1215,
LS_332=1216,
LS_333=1217,
LS_334=1218,
LS_335=1219,
LS_336=1220,
LS_337=1221,
LS_338=1222,
LS_339=1223,
LS_340=1224,
LS_341=1225,
LS_342=1226,
LS_343=1227,
LS_344=1228,
LS_345=1229,
LS_346=1230,
LS_347=1231,
LS_348=1232,
LS_349=1233,
LS_350=1234,
LS_351=1235,
LS_352=1236,
LS_353=1237,
LS_354=1238,
LS_355=1239,
LS_356=1240,
LS_357=1241,
LS_358=1242,
LS_359=1243,
LS_360=1244,
LS_361=1245,
LS_362=1246,
LS_363=1247,
LS_364=1248,
LS_365=1249,
LS_366=1250,
LS_367=1251,
LS_368=1252,
LS_369=1253,
LS_370=1254,
LS_371=1255,
LS_372=1256,
LS_373=1257,
LS_374=1258,
LS_375=1259,
LS_376=1260,
LS_377=1261,
LS_378=1262,
LS_379=1263,
LS_380=1264,
LS_381=1265,
LS_382=1266,
LS_383=1267,
LS_384=1268,
LS_385=1269,
LS_386=1270,
LS_387=1271,
LS_388=1272,
LS_389=1273,
LS_390=1274,
LS_391=1275,
LS_392=1276,
LS_393=1277,
LS_394=1278,
LS_395=1279,
LS_396=1280,
LS_397=1281,
LS_398=1282,
LS_399=1283,
LS_400=1284,
LS_401=1285,
LS_402=1286,
LS_403=1287,
LS_404=1288,
LS_405=1289,
LS_406=1290,
LS_407=1291,
LS_408=1292,
LS_409=1293,
LS_410=1294,
LS_411=1295,
LS_412=1296,
LS_413=1297,
LS_414=1298,
LS_415=1299,
LS_416=1300,
LS_417=1301,
LS_418=1302,
LS_419=1303,
LS_420=1304,
LS_421=1305,
LS_422=1306,
LS_423=1307,
LS_424=1308,
LS_425=1309,
LS_426=1310,
LS_427=1311,
LS_428=1312,
LS_429=1313,
LS_430=1314,
LS_431=1315,
LS_432=1316,
LS_433=1317,
LS_434=1318,
LS_435=1319,
LS_436=1320,
LS_437=1321,
LS_438=1322,
LS_439=1323,
LS_440=1324,
LS_441=1325,
LS_442=1326,
LS_443=1327,
LS_444=1328,
LS_445=1329,
LS_446=1330,
LS_447=1331,
LS_448=1332,
LS_449=1333,
LS_450=1334,
LS_451=1335,
LS_452=1336,
LS_453=1337,
LS_454=1338,
LS_455=1339,
LS_456=1340,
LS_457=1341,
LS_458=1342,
LS_459=1343,
LS_460=1344,
LS_461=1345,
LS_462=1346,
LS_463=1347,
LS_464=1348,
LS_465=1349,
LS_466=1350,
LS_467=1351,
LS_468=1352,
LS_469=1353,
LS_470=1354,
LS_471=1355,
LS_472=1356,
LS_473=1357,
LS_474=1358,
LS_475=1359,
LS_476=1360,
LS_477=1361,
LS_478=1362,
LS_479=1363,
LS_480=1364,
LS_481=1365,
LS_482=1366,
LS_483=1367,
LS_484=1368,
LS_485=1369,
LS_486=1370,
LS_487=1371,
LS_488=1372,
LS_489=1373,
LS_490=1374,
LS_491=1375,
LS_492=1376,
LS_493=1377,
LS_494=1378,
LS_495=1379,
LS_496=1380,
LS_497=1381,
LS_498=1382,
LS_499=1383,
LS_500=1384,
LS_501=1385,
LS_502=1386,
LS_503=1387,
LS_504=1388,
LS_505=1389,
LS_506=1390,
LS_507=1391,
LS_508=1392,
LS_509=1393,
LS_510=1394,
LS_511=1395,
LS_512=1396,
LS_513=1397,
LS_514=1398,
LS_515=1399,
LS_516=1400,
LS_517=1401,
LS_518=1402,
LS_519=1403,
LS_520=1404,
LS_521=1405,
LS_522=1406,
LS_523=1407,
LS_524=1408,
LS_525=1409,
LS_526=1410,
LS_527=1411,
LS_528=1412,
LS_529=1413,
LS_530=1414,
LS_531=1415,
LS_532=1416,
LS_533=1417,
LS_534=1418,
LS_535=1419,
LS_536=1420,
LS_537=1421,
LS_538=1422,
LS_539=1423,
LS_540=1424,
LS_541=1425,
LS_542=1426,
LS_543=1427,
LS_544=1428,
LS_545=1429,
LS_546=1430,
LS_547=1431,
LS_548=1432,
LS_549=1433,
LS_550=1434,
LS_551=1435,
LS_552=1436,
LS_553=1437,
LS_554=1438,
LS_555=1439,
LS_556=1440,
LS_557=1441,
LS_558=1442,
LS_559=1443,
LS_560=1444,
LS_561=1445,
LS_562=1446,
LS_563=1447,
LS_564=1448,
LS_565=1449,
LS_566=1450,
LS_567=1451,
LS_568=1452,
LS_569=1453,
LS_570=1454,
LS_571=1455,
LS_572=1456,
LS_573=1457,
LS_574=1458,
LS_575=1459,
LS_576=1460,
LS_577=1461,
LS_578=1462,
LS_579=1463,
LS_580=1464,
LS_581=1465,
LS_582=1466,
LS_583=1467,
LS_584=1468,
LS_585=1469,
LS_586=1470,
LS_587=1471,
LS_588=1472,
LS_589=1473,
LS_590=1474,
LS_591=1475,
LS_592=1476,
LS_593=1477,
LS_594=1478,
LS_595=1479,
LS_596=1480,
LS_597=1481,
LS_598=1482,
LS_599=1483,
LS_600=1484,
LS_601=1485,
LS_602=1486,
LS_603=1487,
LS_604=1488,
LS_605=1489,
LS_606=1490,
LS_607=1491,
LS_608=1492,
LS_609=1493,
LS_610=1494,
LS_611=1495,
LS_612=1496,
LS_613=1497,
LS_614=1498,
LS_615=1499,
LS_616=1500,
LS_617=1501,
LS_618=1502,
LS_619=1503,
LS_620=1504,
LS_621=1505,
LS_622=1506,
LS_623=1507,
LS_624=1508,
LS_625=1509,
LS_626=1510,
LS_627=1511,
LS_628=1512,
LS_629=1513,
LS_630=1514,
LS_631=1515,
LS_632=1516,
LS_633=1517,
LS_634=1518,
LS_635=1519,
LS_636=1520,
LS_637=1521,
LS_638=1522,
LS_639=1523,
LS_640=1524,
LS_641=1525,
LS_642=1526,
LS_643=1527,
LS_644=1528,
LS_645=1529,
LS_646=1530,
LS_647=1531,
LS_648=1532,
LS_649=1533,
LS_650=1534,
LS_651=1535,
LS_652=1536,
LS_653=1537,
LS_654=1538,
LS_655=1539,
LS_656=1540,
LS_657=1541,
LS_658=1542,
LS_659=1543,
LS_660=1544,
LS_661=1545,
LS_662=1546,
LS_663=1547,
LS_664=1548,
LS_665=1549,
LS_666=1550,
LS_667=1551,
LS_668=1552,
LS_669=1553,
LS_670=1554,
LS_671=1555,
LS_672=1556,
LS_673=1557,
LS_674=1558,
LS_675=1559,
LS_676=1560,
LS_677=1561,
LS_678=1562,
LS_679=1563,
LS_680=1564,
LS_681=1565,
LS_682=1566,
LS_683=1567,
LS_684=1568,
LS_685=1569,
LS_686=1570,
LS_687=1571,
LS_688=1572,
LS_689=1573,
LS_690=1574,
LS_691=1575,
LS_692=1576,
LS_693=1577,
LS_694=1578,
LS_695=1579,
LS_696=1580,
LS_697=1581,
LS_698=1582,
LS_699=1583,
LS_700=1584,
LS_701=1585,
LS_702=1586,
LS_703=1587,
LS_704=1588,
LS_705=1589,
LS_706=1590,
LS_707=1591,
LS_708=1592,
LS_709=1593,
LS_710=1594,
LS_711=1595,
LS_712=1596,
LS_713=1597,
LS_714=1598,
LS_715=1599,
LS_716=1600,
LS_717=1601,
LS_718=1602,
LS_719=1603,
LS_720=1604,
LS_721=1605,
LS_722=1606,
LS_723=1607,
LS_724=1608,
LS_725=1609,
LS_726=1610,
LS_727=1611,
LS_728=1612,
LS_729=1613,
LS_730=1614,
LS_731=1615,
LS_732=1616,
LS_733=1617,
LS_734=1618,
LS_735=1619,
LS_736=1620,
LS_737=1621,
LS_738=1622,
LS_739=1623,
LS_740=1624,
LS_741=1625,
LS_742=1626,
LS_743=1627,
LS_744=1628,
LS_745=1629,
LS_746=1630,
LS_747=1631,
LS_748=1632,
LS_749=1633,
LS_750=1634,
LS_751=1635,
LS_752=1636,
LS_753=1637,
LS_754=1638,
LS_755=1639,
LF__sov_blit=1640,
LF__sov_local_probe=1641,
LF_accadd_rax_h=1642,
LF_accadd_rcx_h=1643,
LF_add_imm=1644,
LF_add_into=1645,
LF_add_rax_mem=1646,
LF_add_rax_rcx=1647,
LF_add_rax_reg=1648,
LF_add_rax_slot=1649,
LF_addp=1650,
LF_alias_chunk=1651,
LF_align32=1652,
LF_and_rax_reg=1653,
LF_apply_aliases=1654,
LF_arith_imm=1655,
LF_atom_str_type=1656,
LF_bin_k=1657,
LF_bin_mem_ok_k=1658,
LF_bin_mem_opc_k=1659,
LF_bin_mem_opok_k=1660,
LF_bin_memop_k=1661,
LF_bin_regop_k=1662,
LF_bin_rslot=1663,
LF_binary_sign=1664,
LF_bitop_n=1665,
LF_block_fixup_push=1666,
LF_body=1667,
LF_br_relax=1668,
LF_bt_prep=1669,
LF_build_del_map=1670,
LF_build_inl_set=1671,
LF_build_ret_par=1672,
LF_ca_hash_of=1673,
LF_ca_maybe=1674,
LF_ca_put=1675,
LF_ca_seed=1676,
LF_calln=1677,
LF_canary_check=1678,
LF_canary_die=1679,
LF_canary_store=1680,
LF_cfind1=1681,
LF_cfind1n=1682,
LF_cflush=1683,
LF_cflush_all=1684,
LF_cflush_globs=1685,
LF_chk_div_overflow=1686,
LF_chk_mem=1687,
LF_chk_ov=1688,
LF_chk_zrcx=1689,
LF_chk_zreg=1690,
LF_cmp_rax_imm=1691,
LF_cmp_rax_rcx=1692,
LF_cmp_rax_reg=1693,
LF_cmp_reg_imm=1694,
LF_cmp_reg_rax=1695,
LF_cmp_reg_reg=1696,
LF_cn_build=1697,
LF_cn_lookup=1698,
LF_cn_sync=1699,
LF_compile=1700,
LF_compound=1701,
LF_compound_do=1702,
LF_cops=1703,
LF_copyargs=1704,
LF_cp_len_of=1705,
LF_cp_txt_of=1706,
LF_cset=1707,
LF_cut=1708,
LF_cut_full=1709,
LF_cutn=1710,
LF_dbg_decimal=1711,
LF_dbg_write=1712,
LF_dce_globals=1713,
LF_dce_prune=1714,
LF_dead_iota=1715,
LF_dec_txt=1716,
LF_dec_var=1717,
LF_delegate_core=1718,
LF_delegate_name=1719,
LF_delegate_resolve=1720,
LF_digitb=1721,
LF_dir_of=1722,
LF_dirname=1723,
LF_div_magic=1724,
LF_do_print_one=1725,
LF_do_print_times=1726,
LF_drop_str=1727,
LF_emit=1728,
LF_emit2=1729,
LF_emit3=1730,
LF_emit4=1731,
LF_emit8=1732,
LF_emit_abi_call=1733,
LF_emit_addsub_slot=1734,
LF_emit_alloc=1735,
LF_emit_canary_fail=1736,
LF_emit_canary_seed=1737,
LF_emit_cmov_x_rdi=1738,
LF_emit_cmp_rax_scaled=1739,
LF_emit_cmp_rcx_scaled=1740,
LF_emit_cmp_reg_scaled=1741,
LF_emit_crash_handler=1742,
LF_emit_crash_install=1743,
LF_emit_divmod_imm=1744,
LF_emit_f64_canon1_slow=1745,
LF_emit_f64_canon_slow=1746,
LF_emit_fib_iter=1747,
LF_emit_lea_arg=1748,
LF_emit_lea_rax=1749,
LF_emit_lea_rdi_xs=1750,
LF_emit_lea_slot2p1=1751,
LF_emit_mmap_k=1752,
LF_emit_mov_rcx_h=1753,
LF_emit_mov_rcx_scaled=1754,
LF_emit_mov_slot=1755,
LF_emit_movzx_rax_bi=1756,
LF_emit_nodump=1757,
LF_emit_op=1758,
LF_emit_op_k=1759,
LF_emit_peek_rax=1760,
LF_emit_pie_walk=1761,
LF_emit_print=1762,
LF_emit_print_int=1763,
LF_emit_rax_abs=1764,
LF_emit_rax_scaled=1765,
LF_emit_scaled_reg=1766,
LF_emit_stack_wipe=1767,
LF_emit_start=1768,
LF_emit_store_abs=1769,
LF_emit_store_abs_rax=1770,
LF_emit_store_scaled_rax=1771,
LF_emit_streq=1772,
LF_emit_strlen=1773,
LF_emit_sys_do=1774,
LF_emit_sys_exit=1775,
LF_emit_sys_num=1776,
LF_emit_trap_stub=1777,
LF_emit_tswitch=1778,
LF_emit_used=1779,
LF_emit_write_lit=1780,
LF_ends_times=1781,
LF_err_where=1782,
LF_esp_init=1783,
LF_esplit_n=1784,
LF_expr=1785,
LF_expr_atom=1786,
LF_expr_atom_word=1787,
LF_expr_body=1788,
LF_expr_call=1789,
LF_expr_cascade=1790,
LF_expr_index=1791,
LF_expr_index_operand=1792,
LF_expr_span=1793,
LF_fail=1794,
LF_fast_ret=1795,
LF_fast_ret_do=1796,
LF_fdx_idxoff=1797,
LF_fib_call_var=1798,
LF_fib_of=1799,
LF_fiblike=1800,
LF_find_col=1801,
LF_find_col_q=1802,
LF_find_last_sp=1803,
LF_find_sep=1804,
LF_find_sep_do=1805,
LF_fl_expand=1806,
LF_flor_range=1807,
LF_fmt_file=1808,
LF_fn_hmk=1809,
LF_fn_lookup=1810,
LF_fn_sync=1811,
LF_fold_bin=1812,
LF_fold_mem_h=1813,
LF_fold_rax_h=1814,
LF_fop=1815,
LF_fop2=1816,
LF_fop3=1817,
LF_frame_wipe=1818,
LF_fsem_build=1819,
LF_fsem_mark_str=1820,
LF_fsem_put=1821,
LF_fsem_slot=1822,
LF_fuse_cmp=1823,
LF_fuse_cmp_operands=1824,
LF_fuse_jcc=1825,
LF_fuse_operand=1826,
LF_fx_assign_parts=1827,
LF_fx_binop=1828,
LF_fx_canon1_xmm=1829,
LF_fx_canon1_xmm2=1830,
LF_fx_canon_xmm=1831,
LF_fx_canon_xmm2=1832,
LF_fx_collect=1833,
LF_fx_cvt_bits=1834,
LF_fx_emit=1835,
LF_fx_emit_fromi=1836,
LF_fx_emit_ir=1837,
LF_fx_flit=1838,
LF_fx_leaf_ok=1839,
LF_fx_leaf_rax=1840,
LF_fx_lp1=1841,
LF_fx_movaps=1842,
LF_fx_movq_gx=1843,
LF_fx_movq_rx=1844,
LF_fx_movq_xr=1845,
LF_fx_ok=1846,
LF_fx_ok_ir=1847,
LF_fx_opc=1848,
LF_fx_opsd=1849,
LF_fx_parse=1850,
LF_fx_region_stmt=1851,
LF_fx_scan=1852,
LF_fx_tree_ir=1853,
LF_fx_var_add=1854,
LF_fx_var_idx=1855,
LF_fxb_add_line=1856,
LF_fxb_add_tree=1857,
LF_fxl_parse_marker=1858,
LF_gn_build=1859,
LF_gn_lookup=1860,
LF_gn_sync=1861,
LF_here=1862,
LF_hexval=1863,
LF_homereg=1864,
LF_i2s=1865,
LF_idiv_reg=1866,
LF_ik_cached=1867,
LF_ilt_build=1868,
LF_ilt_sync=1869,
LF_imul_rax_rcx=1870,
LF_imul_rax_reg=1871,
LF_imul_rax_reg_imm=1872,
LF_inc_span_hash=1873,
LF_inc_var=1874,
LF_indent_of=1875,
LF_inl2_lmeas=1876,
LF_inl2_lnum=1877,
LF_inl2_lp=1878,
LF_inl2_lsum=1879,
LF_inl_itos=1880,
LF_inl_lookup=1881,
LF_inl_put=1882,
LF_inl_site_present=1883,
LF_inl_trivial=1884,
LF_inl_try_add=1885,
LF_inl_try_add_ml=1886,
LF_inl_wordop=1887,
LF_intern=1888,
LF_intern_ensure=1889,
LF_intern_fast_do=1890,
LF_intern_grow=1891,
LF_intern_kid=1892,
LF_intern_kid_full=1893,
LF_intern_kid_h=1894,
LF_intern_kid_n=1895,
LF_intern_kid_n_full=1896,
LF_intern_nz=1897,
LF_is_imm=1898,
LF_is_imm_n=1899,
LF_is_lit=1900,
LF_is_mac=1901,
LF_is_rel=1902,
LF_is_task_hdr=1903,
LF_ix_find=1904,
LF_ix_name_ok=1905,
LF_j_abv=1906,
LF_j_par=1907,
LF_jae=1908,
LF_jb=1909,
LF_jg=1910,
LF_jge=1911,
LF_jl=1912,
LF_jle=1913,
LF_jmp=1914,
LF_jne=1915,
LF_jnp=1916,
LF_jnz=1917,
LF_join=1918,
LF_jz=1919,
LF_kg_tbl_g=1920,
LF_kgrow_pool=1921,
LF_kid_init=1922,
LF_lea_ok=1923,
LF_leaf8_scan=1924,
LF_leave=1925,
LF_leave_reload=1926,
LF_length=1927,
LF_letter=1928,
LF_lh_alloc=1929,
LF_lh_grow=1930,
LF_lim_source_const=1931,
LF_lines_join=1932,
LF_lines_of=1933,
LF_lines_of_fast=1934,
LF_list_idx=1935,
LF_list_reuse=1936,
LF_lit_expr_len=1937,
LF_lit_len=1938,
LF_load_file=1939,
LF_load_glob=1940,
LF_load_loc=1941,
LF_loadv=1942,
LF_loadv_rcx=1943,
LF_loadv_rdi=1944,
LF_loadv_rdx=1945,
LF_loadv_rsi=1946,
LF_loc_off=1947,
LF_look=1948,
LF_lsh_find_full=1949,
LF_lsh_reset=1950,
LF_lsha2=1951,
LF_lshf2=1952,
LF_main=1953,
LF_mark=1954,
LF_mark_fn_str=1955,
LF_mark_str=1956,
LF_mem_peek_byte=1957,
LF_mem_poke_byte_imm=1958,
LF_mem_poke_byte_reg=1959,
LF_mem_scaled=1960,
LF_memabs_scaled=1961,
LF_ml_calls_ok=1962,
LF_ml_collect=1963,
LF_ml_collect_cached=1964,
LF_ml_lookup=1965,
LF_ml_rename=1966,
LF_ml_validate_expr=1967,
LF_mlc_tab_ensure=1968,
LF_mlt_build=1969,
LF_mlt_sync=1970,
LF_mov_rax_rcx=1971,
LF_mov_rax_rdi=1972,
LF_mov_rcx_rax=1973,
LF_mov_rcx_reg=1974,
LF_mov_rdi_rax=1975,
LF_mov_rsi_rax=1976,
LF_name_ok=1977,
LF_native_blob_open=1978,
LF_native_blob_read=1979,
LF_next_evt=1980,
LF_nhash=1981,
LF_nind=1982,
LF_nl_prep=1983,
LF_nm_lookup=1984,
LF_nmt_build=1985,
LF_nmt_sync=1986,
LF_now_ns=1987,
LF_num_of=1988,
LF_num_of_n=1989,
LF_oc_here=1990,
LF_ocget=1991,
LF_ocgrow=1992,
LF_ocput=1993,
LF_ocput2=1994,
LF_ocset=1995,
LF_op_low3=1996,
LF_op_rex_b=1997,
LF_op_rex_r=1998,
LF_or_rax_reg=1999,
LF_par_cores=2000,
LF_par_dup_log=2001,
LF_par_export=2002,
LF_par_intern=2003,
LF_par_merge=2004,
LF_par_pkstr=2005,
LF_par_sentry=2006,
LF_par_setup=2007,
LF_par_sig_calc=2008,
LF_par_slen=2009,
LF_par_wraw=2010,
LF_par_wsseg=2011,
LF_par_wstr=2012,
LF_parse_sq=2013,
LF_parse_sq_n=2014,
LF_patch=2015,
LF_pd_eqr=2016,
LF_pd_isroot=2017,
LF_pd_lines_result=2018,
LF_pd_load_xtra=2019,
LF_pd_mkrtab=2020,
LF_pd_mktab=2021,
LF_pd_probe=2022,
LF_pd_put=2023,
LF_pd_radd=2024,
LF_pd_scan_line=2025,
LF_pd_u_has=2026,
LF_pd_u_put=2027,
LF_pe0=2028,
LF_pe1=2029,
LF_peek_home=2030,
LF_peek_rax_h=2031,
LF_peek_reg_h=2032,
LF_pf_movb=2033,
LF_pf_movdqu=2034,
LF_pic_in=2035,
LF_pic_io=2036,
LF_pk_sync=2037,
LF_pkacc=2038,
LF_pkpeek=2039,
LF_pkpeek_n=2040,
LF_plain_name=2041,
LF_plain_name_n=2042,
LF_plat_canary=2043,
LF_plat_used=2044,
LF_plog_cset=2045,
LF_plog_h0=2046,
LF_plog_h1=2047,
LF_plog_kn=2048,
LF_plog_mark=2049,
LF_plog_str=2050,
LF_pm_apply=2051,
LF_pm_commit=2052,
LF_pm_copy=2053,
LF_pm_dbg=2054,
LF_pm_dbg3=2055,
LF_pm_flush_all=2056,
LF_pm_flush_globs=2057,
LF_pm_flush_name=2058,
LF_pm_import_patches=2059,
LF_pm_init=2060,
LF_pm_ms=2061,
LF_pm_name_read=2062,
LF_pm_note3=2063,
LF_poke2=2064,
LF_poke4=2065,
LF_poke8=2066,
LF_pop_rax=2067,
LF_popblk=2068,
LF_prep_main=2069,
LF_print_const=2070,
LF_prof_capture=2071,
LF_prof_emit=2072,
LF_prof_emit_n=2073,
LF_prof_key=2074,
LF_prof_report=2075,
LF_prof_strlen_stub=2076,
LF_prof_value=2077,
LF_prolog=2078,
LF_prune_dead=2079,
LF_pu_find_use=2080,
LF_pu_nl=2081,
LF_pull_uses=2082,
LF_pure_mul_atom=2083,
LF_pure_mul_term=2084,
LF_push_rax=2085,
LF_put=2086,
LF_qualify=2087,
LF_raw_blob_size=2088,
LF_raw_emitter_blob=2089,
LF_raw_emitter_load_global=2090,
LF_raw_emitter_plan=2091,
LF_raw_emitter_try=2092,
LF_raw_scaled=2093,
LF_rax_imm=2094,
LF_rax_mac=2095,
LF_rax_str=2096,
LF_rax_wide=2097,
LF_rcx_imm=2098,
LF_rdi_imm=2099,
LF_regslot2=2100,
LF_ren_word=2101,
LF_repl=2102,
LF_repl_do=2103,
LF_restores=2104,
LF_ret=2105,
LF_rexx=2106,
LF_rhs_pure=2107,
LF_rp_arg_str=2108,
LF_rp_atom_ok=2109,
LF_rp_is_assign=2110,
LF_rp_scan=2111,
LF_rp_type_of=2112,
LF_rpp_repeat_prepass=2113,
LF_rpx_dec=2114,
LF_rpx_nonspace=2115,
LF_rt_splice_all=2116,
LF_run_exec=2117,
LF_run_prog=2118,
LF_sc_allowed=2119,
LF_sc_balanced=2120,
LF_sc_commut=2121,
LF_sc_disp=2122,
LF_sc_emit_op=2123,
LF_sc_emit_op_imm=2124,
LF_sc_rcx=2125,
LF_scaled_rdx=2126,
LF_scaled_rsi=2127,
LF_scaled_shape=2128,
LF_scut=2129,
LF_scutr=2130,
LF_seed_str_fns=2131,
LF_sel_ccb=2132,
LF_sel_ccswap=2133,
LF_sel_emit=2134,
LF_sel_emit_cmp=2135,
LF_sel_fast=2136,
LF_sel_lo3=2137,
LF_sel_oper=2138,
LF_sel_val=2139,
LF_set_add=2140,
LF_set_h=2141,
LF_set_has=2142,
LF_setcc=2143,
LF_setcc_k=2144,
LF_sf_build=2145,
LF_sf_lookup=2146,
LF_sf_sync=2147,
LF_sg_cat3=2148,
LF_sg_cat6=2149,
LF_sg_ind=2150,
LF_sg_len=2151,
LF_sg_lookup=2152,
LF_sg_match=2153,
LF_sg_match_n=2154,
LF_sg_text=2155,
LF_sg_toks=2156,
LF_sgt_build=2157,
LF_sgt_sync=2158,
LF_si_is_wrap=2159,
LF_si_opk=2160,
LF_si_parse=2161,
LF_si_skip_sp=2162,
LF_si_word_end=2163,
LF_sibx=2164,
LF_skip_body=2165,
LF_slot=2166,
LF_sp_find_inc=2167,
LF_sp_has_include=2168,
LF_sp_hinc_lim=2169,
LF_sp_inc_spec=2170,
LF_sp_lskip=2171,
LF_sp_splice_text=2172,
LF_space_make=2173,
LF_span_eq=2174,
LF_span_is_peek=2175,
LF_span_str=2176,
LF_span_suffix=2177,
LF_span_word=2178,
LF_spawn_arg=2179,
LF_spawn_emit=2180,
LF_spawn_finish=2181,
LF_splice_inc=2182,
LF_split_args=2183,
LF_sq_square=2184,
LF_starts=2185,
LF_stmt=2186,
LF_stmt_join_op=2187,
LF_stmt_leave_op=2188,
LF_store_glob=2189,
LF_store_loc=2190,
LF_store_rdx_h=2191,
LF_storev=2192,
LF_strip=2193,
LF_strip_span=2194,
LF_strip_trail=2195,
LF_stub_diet=2196,
LF_sub_into=2197,
LF_sub_rax_rcx=2198,
LF_sub_rax_reg=2199,
LF_sub_rax_slot=2200,
LF_sv_lookup=2201,
LF_svt_build=2202,
LF_svt_sync=2203,
LF_swap_op=2204,
LF_sysc=2205,
LF_sysc_raw=2206,
LF_take_use=2207,
LF_tco_allowed=2208,
LF_test_rax=2209,
LF_thread_tail=2210,
LF_tk_grow=2211,
LF_tk_is_name=2212,
LF_tk_lex=2213,
LF_tk_push=2214,
LF_topdefs=2215,
LF_try_alloc_imm=2216,
LF_try_append_while=2217,
LF_try_bytecount_while=2218,
LF_try_cat_while=2219,
LF_try_count_while=2220,
LF_try_def_peek=2221,
LF_try_fill_while=2222,
LF_try_fp_dot=2223,
LF_try_fx_loop=2224,
LF_try_fx_loop_brk=2225,
LF_try_inline_call=2226,
LF_try_inline_call_idx=2227,
LF_try_inline_pkb=2228,
LF_try_lea_arg=2229,
LF_try_listsum_while=2230,
LF_try_mem=2231,
LF_try_patfill_while=2232,
LF_try_peekscan_while=2233,
LF_try_sbss=2234,
LF_try_scaled_mem=2235,
LF_try_sel_if=2236,
LF_try_self_chain=2237,
LF_try_self_infix=2238,
LF_try_slot_forms=2239,
LF_try_stmt_inline=2240,
LF_try_tail_call=2241,
LF_twin_idx=2242,
LF_u_prep=2243,
LF_unesc=2244,
LF_use_one=2245,
LF_walk_normalized_equal=2246,
LF_walk_range=2247,
LF_walk_scratch_push=2248,
LF_walk_word_view=2249,
LF_wbuf_flush=2250,
LF_win_rare=2251,
LF_word_id=2252,
LF_word_id_at=2253,
LF_wordchar=2254,
LF_write_elf=2255,
LF_xor_rax=2256,
LF_xor_rax_reg=2257,
LF_zz_g2=2258
};
static inline S lo__sov_blit(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF__sov_blit])(t,a0,a1,a2);}
static inline S lo__sov_local_probe(U *t, S a0, S a1, S a2, S a3, S a4, S a5){return ((S (*)(U*,S,S,S,S,S,S))(U)t[LF__sov_local_probe])(t,a0,a1,a2,a3,a4,a5);}
static inline S lo_accadd_rax_h(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_accadd_rax_h])(t,a0);}
static inline S lo_accadd_rcx_h(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_accadd_rcx_h])(t,a0);}
static inline S lo_add_imm(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_add_imm])(t,a0,a1);}
static inline S lo_add_into(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_add_into])(t,a0,a1);}
static inline S lo_add_rax_mem(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_add_rax_mem])(t,a0);}
static inline S lo_add_rax_rcx(U *t){return ((S (*)(U*))(U)t[LF_add_rax_rcx])(t);}
static inline S lo_add_rax_reg(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_add_rax_reg])(t,a0);}
static inline S lo_add_rax_slot(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_add_rax_slot])(t,a0);}
static inline S lo_addp(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_addp])(t,a0,a1,a2);}
static inline S lo_alias_chunk(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_alias_chunk])(t,a0,a1);}
static inline S lo_align32(U *t){return ((S (*)(U*))(U)t[LF_align32])(t);}
static inline S lo_and_rax_reg(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_and_rax_reg])(t,a0);}
static inline S lo_apply_aliases(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_apply_aliases])(t,a0);}
static inline S lo_arith_imm(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_arith_imm])(t,a0,a1);}
static inline S lo_atom_str_type(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_atom_str_type])(t,a0);}
static inline S lo_bin_k(U *t, S a0, S a1, S a2, S a3, S a4, S a5, S a6){return ((S (*)(U*,S,S,S,S,S,S,S))(U)t[LF_bin_k])(t,a0,a1,a2,a3,a4,a5,a6);}
static inline S lo_bin_mem_ok_k(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_bin_mem_ok_k])(t,a0,a1);}
static inline S lo_bin_mem_opc_k(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_bin_mem_opc_k])(t,a0);}
static inline S lo_bin_mem_opok_k(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_bin_mem_opok_k])(t,a0);}
static inline S lo_bin_memop_k(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_bin_memop_k])(t,a0,a1);}
static inline S lo_bin_regop_k(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_bin_regop_k])(t,a0,a1);}
static inline S lo_bin_rslot(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_bin_rslot])(t,a0);}
static inline S lo_binary_sign(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_binary_sign])(t,a0,a1);}
static inline S lo_bitop_n(U *t, S a0, S a1, S a2, S a3, S a4){return ((S (*)(U*,S,S,S,S,S))(U)t[LF_bitop_n])(t,a0,a1,a2,a3,a4);}
static inline S lo_block_fixup_push(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_block_fixup_push])(t,a0);}
static inline S lo_body(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_body])(t,a0);}
static inline S lo_br_relax(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_br_relax])(t,a0,a1);}
static inline S lo_bt_prep(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_bt_prep])(t,a0);}
static inline S lo_build_del_map(U *t){return ((S (*)(U*))(U)t[LF_build_del_map])(t);}
static inline S lo_build_inl_set(U *t){return ((S (*)(U*))(U)t[LF_build_inl_set])(t);}
static inline S lo_build_ret_par(U *t){return ((S (*)(U*))(U)t[LF_build_ret_par])(t);}
static inline S lo_ca_hash_of(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_ca_hash_of])(t,a0);}
static inline S lo_ca_maybe(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_ca_maybe])(t,a0,a1);}
static inline S lo_ca_put(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_ca_put])(t,a0);}
static inline S lo_ca_seed(U *t){return ((S (*)(U*))(U)t[LF_ca_seed])(t);}
static inline S lo_calln(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_calln])(t,a0);}
static inline S lo_canary_check(U *t){return ((S (*)(U*))(U)t[LF_canary_check])(t);}
static inline S lo_canary_die(U *t){return ((S (*)(U*))(U)t[LF_canary_die])(t);}
static inline S lo_canary_store(U *t){return ((S (*)(U*))(U)t[LF_canary_store])(t);}
static inline S lo_cfind1(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_cfind1])(t,a0,a1);}
static inline S lo_cfind1n(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_cfind1n])(t,a0,a1,a2,a3);}
static inline S lo_cflush(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_cflush])(t,a0);}
static inline S lo_cflush_all(U *t){return ((S (*)(U*))(U)t[LF_cflush_all])(t);}
static inline S lo_cflush_globs(U *t){return ((S (*)(U*))(U)t[LF_cflush_globs])(t);}
static inline S lo_chk_div_overflow(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_chk_div_overflow])(t,a0);}
static inline S lo_chk_mem(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_chk_mem])(t,a0);}
static inline S lo_chk_ov(U *t){return ((S (*)(U*))(U)t[LF_chk_ov])(t);}
static inline S lo_chk_zrcx(U *t){return ((S (*)(U*))(U)t[LF_chk_zrcx])(t);}
static inline S lo_chk_zreg(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_chk_zreg])(t,a0);}
static inline S lo_cmp_rax_imm(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_cmp_rax_imm])(t,a0);}
static inline S lo_cmp_rax_rcx(U *t){return ((S (*)(U*))(U)t[LF_cmp_rax_rcx])(t);}
static inline S lo_cmp_rax_reg(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_cmp_rax_reg])(t,a0);}
static inline S lo_cmp_reg_imm(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_cmp_reg_imm])(t,a0,a1);}
static inline S lo_cmp_reg_rax(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_cmp_reg_rax])(t,a0);}
static inline S lo_cmp_reg_reg(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_cmp_reg_reg])(t,a0,a1);}
static inline S lo_cn_build(U *t){return ((S (*)(U*))(U)t[LF_cn_build])(t);}
static inline S lo_cn_lookup(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_cn_lookup])(t,a0);}
static inline S lo_cn_sync(U *t){return ((S (*)(U*))(U)t[LF_cn_sync])(t);}
static inline S lo_compile(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_compile])(t,a0);}
static inline S lo_compound(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_compound])(t,a0);}
static inline S lo_compound_do(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_compound_do])(t,a0);}
static inline S lo_cops(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_cops])(t,a0);}
static inline S lo_copyargs(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_copyargs])(t,a0);}
static inline S lo_cp_len_of(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_cp_len_of])(t,a0);}
static inline S lo_cp_txt_of(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_cp_txt_of])(t,a0);}
static inline S lo_cset(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_cset])(t,a0,a1);}
static inline S lo_cut(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_cut])(t,a0,a1,a2);}
static inline S lo_cut_full(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_cut_full])(t,a0,a1,a2);}
static inline S lo_cutn(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_cutn])(t,a0,a1,a2,a3);}
static inline S lo_dbg_decimal(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_dbg_decimal])(t,a0);}
static inline S lo_dbg_write(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_dbg_write])(t,a0);}
static inline S lo_dce_globals(U *t){return ((S (*)(U*))(U)t[LF_dce_globals])(t);}
static inline S lo_dce_prune(U *t){return ((S (*)(U*))(U)t[LF_dce_prune])(t);}
static inline S lo_dead_iota(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_dead_iota])(t,a0);}
static inline S lo_dec_txt(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_dec_txt])(t,a0);}
static inline S lo_dec_var(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_dec_var])(t,a0);}
static inline S lo_delegate_core(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_delegate_core])(t,a0,a1,a2);}
static inline S lo_delegate_name(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_delegate_name])(t,a0,a1,a2);}
static inline S lo_delegate_resolve(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_delegate_resolve])(t,a0);}
static inline S lo_digitb(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_digitb])(t,a0);}
static inline S lo_dir_of(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_dir_of])(t,a0);}
static inline S lo_dirname(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_dirname])(t,a0);}
static inline S lo_div_magic(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_div_magic])(t,a0);}
static inline S lo_do_print_one(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_do_print_one])(t,a0);}
static inline S lo_do_print_times(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_do_print_times])(t,a0,a1);}
static inline S lo_drop_str(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_drop_str])(t,a0);}
static inline S lo_emit(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_emit])(t,a0);}
static inline S lo_emit2(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_emit2])(t,a0,a1);}
static inline S lo_emit3(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_emit3])(t,a0,a1,a2);}
static inline S lo_emit4(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_emit4])(t,a0);}
static inline S lo_emit8(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_emit8])(t,a0);}
static inline S lo_emit_abi_call(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_emit_abi_call])(t,a0,a1);}
static inline S lo_emit_addsub_slot(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_emit_addsub_slot])(t,a0,a1,a2);}
static inline S lo_emit_alloc(U *t){return ((S (*)(U*))(U)t[LF_emit_alloc])(t);}
static inline S lo_emit_canary_fail(U *t){return ((S (*)(U*))(U)t[LF_emit_canary_fail])(t);}
static inline S lo_emit_canary_seed(U *t){return ((S (*)(U*))(U)t[LF_emit_canary_seed])(t);}
static inline S lo_emit_cmov_x_rdi(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_emit_cmov_x_rdi])(t,a0,a1);}
static inline S lo_emit_cmp_rax_scaled(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_emit_cmp_rax_scaled])(t,a0,a1,a2);}
static inline S lo_emit_cmp_rcx_scaled(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_emit_cmp_rcx_scaled])(t,a0,a1,a2);}
static inline S lo_emit_cmp_reg_scaled(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_emit_cmp_reg_scaled])(t,a0,a1,a2,a3);}
static inline S lo_emit_crash_handler(U *t){return ((S (*)(U*))(U)t[LF_emit_crash_handler])(t);}
static inline S lo_emit_crash_install(U *t){return ((S (*)(U*))(U)t[LF_emit_crash_install])(t);}
static inline S lo_emit_divmod_imm(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_emit_divmod_imm])(t,a0,a1);}
static inline S lo_emit_f64_canon1_slow(U *t){return ((S (*)(U*))(U)t[LF_emit_f64_canon1_slow])(t);}
static inline S lo_emit_f64_canon_slow(U *t){return ((S (*)(U*))(U)t[LF_emit_f64_canon_slow])(t);}
static inline S lo_emit_fib_iter(U *t){return ((S (*)(U*))(U)t[LF_emit_fib_iter])(t);}
static inline S lo_emit_lea_arg(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_emit_lea_arg])(t,a0,a1,a2);}
static inline S lo_emit_lea_rax(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_emit_lea_rax])(t,a0,a1);}
static inline S lo_emit_lea_rdi_xs(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_emit_lea_rdi_xs])(t,a0,a1);}
static inline S lo_emit_lea_slot2p1(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_emit_lea_slot2p1])(t,a0,a1);}
static inline S lo_emit_mmap_k(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_emit_mmap_k])(t,a0);}
static inline S lo_emit_mov_rcx_h(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_emit_mov_rcx_h])(t,a0);}
static inline S lo_emit_mov_rcx_scaled(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_emit_mov_rcx_scaled])(t,a0,a1,a2);}
static inline S lo_emit_mov_slot(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_emit_mov_slot])(t,a0,a1);}
static inline S lo_emit_movzx_rax_bi(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_emit_movzx_rax_bi])(t,a0,a1);}
static inline S lo_emit_nodump(U *t){return ((S (*)(U*))(U)t[LF_emit_nodump])(t);}
static inline S lo_emit_op(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_emit_op])(t,a0);}
static inline S lo_emit_op_k(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_emit_op_k])(t,a0);}
static inline S lo_emit_peek_rax(U *t){return ((S (*)(U*))(U)t[LF_emit_peek_rax])(t);}
static inline S lo_emit_pie_walk(U *t){return ((S (*)(U*))(U)t[LF_emit_pie_walk])(t);}
static inline S lo_emit_print(U *t){return ((S (*)(U*))(U)t[LF_emit_print])(t);}
static inline S lo_emit_print_int(U *t){return ((S (*)(U*))(U)t[LF_emit_print_int])(t);}
static inline S lo_emit_rax_abs(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_emit_rax_abs])(t,a0,a1);}
static inline S lo_emit_rax_scaled(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_emit_rax_scaled])(t,a0,a1,a2);}
static inline S lo_emit_scaled_reg(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_emit_scaled_reg])(t,a0,a1,a2,a3);}
static inline S lo_emit_stack_wipe(U *t){return ((S (*)(U*))(U)t[LF_emit_stack_wipe])(t);}
static inline S lo_emit_start(U *t){return ((S (*)(U*))(U)t[LF_emit_start])(t);}
static inline S lo_emit_store_abs(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_emit_store_abs])(t,a0,a1,a2);}
static inline S lo_emit_store_abs_rax(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_emit_store_abs_rax])(t,a0,a1);}
static inline S lo_emit_store_scaled_rax(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_emit_store_scaled_rax])(t,a0,a1,a2);}
static inline S lo_emit_streq(U *t){return ((S (*)(U*))(U)t[LF_emit_streq])(t);}
static inline S lo_emit_strlen(U *t){return ((S (*)(U*))(U)t[LF_emit_strlen])(t);}
static inline S lo_emit_sys_do(U *t){return ((S (*)(U*))(U)t[LF_emit_sys_do])(t);}
static inline S lo_emit_sys_exit(U *t){return ((S (*)(U*))(U)t[LF_emit_sys_exit])(t);}
static inline S lo_emit_sys_num(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_emit_sys_num])(t,a0);}
static inline S lo_emit_trap_stub(U *t){return ((S (*)(U*))(U)t[LF_emit_trap_stub])(t);}
static inline S lo_emit_tswitch(U *t){return ((S (*)(U*))(U)t[LF_emit_tswitch])(t);}
static inline S lo_emit_used(U *t){return ((S (*)(U*))(U)t[LF_emit_used])(t);}
static inline S lo_emit_write_lit(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_emit_write_lit])(t,a0);}
static inline S lo_ends_times(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_ends_times])(t,a0);}
static inline S lo_err_where(U *t){return ((S (*)(U*))(U)t[LF_err_where])(t);}
static inline S lo_esp_init(U *t){return ((S (*)(U*))(U)t[LF_esp_init])(t);}
static inline S lo_esplit_n(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_esplit_n])(t,a0,a1);}
static inline S lo_expr(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_expr])(t,a0);}
static inline S lo_expr_atom(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_expr_atom])(t,a0);}
static inline S lo_expr_atom_word(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_expr_atom_word])(t,a0);}
static inline S lo_expr_body(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_expr_body])(t,a0);}
static inline S lo_expr_call(U *t, S a0, S a1, S a2, S a3, S a4, S a5, S a6){return ((S (*)(U*,S,S,S,S,S,S,S))(U)t[LF_expr_call])(t,a0,a1,a2,a3,a4,a5,a6);}
static inline S lo_expr_cascade(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_expr_cascade])(t,a0,a1);}
static inline S lo_expr_index(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_expr_index])(t,a0,a1,a2,a3);}
static inline S lo_expr_index_operand(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_expr_index_operand])(t,a0,a1,a2,a3);}
static inline S lo_expr_span(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_expr_span])(t,a0,a1);}
static inline S lo_fail(U *t){return ((S (*)(U*))(U)t[LF_fail])(t);}
static inline S lo_fast_ret(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fast_ret])(t,a0);}
static inline S lo_fast_ret_do(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_fast_ret_do])(t,a0,a1);}
static inline S lo_fdx_idxoff(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_fdx_idxoff])(t,a0,a1);}
static inline S lo_fib_call_var(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_fib_call_var])(t,a0,a1);}
static inline S lo_fib_of(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fib_of])(t,a0);}
static inline S lo_fiblike(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_fiblike])(t,a0,a1,a2);}
static inline S lo_find_col(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_find_col])(t,a0);}
static inline S lo_find_col_q(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_find_col_q])(t,a0);}
static inline S lo_find_last_sp(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_find_last_sp])(t,a0);}
static inline S lo_find_sep(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_find_sep])(t,a0);}
static inline S lo_find_sep_do(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_find_sep_do])(t,a0);}
static inline S lo_fl_expand(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fl_expand])(t,a0);}
static inline S lo_flor_range(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_flor_range])(t,a0,a1,a2,a3);}
static inline S lo_fmt_file(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fmt_file])(t,a0);}
static inline S lo_fn_hmk(U *t){return ((S (*)(U*))(U)t[LF_fn_hmk])(t);}
static inline S lo_fn_lookup(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fn_lookup])(t,a0);}
static inline S lo_fn_sync(U *t){return ((S (*)(U*))(U)t[LF_fn_sync])(t);}
static inline S lo_fold_bin(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_fold_bin])(t,a0,a1,a2);}
static inline S lo_fold_mem_h(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_fold_mem_h])(t,a0,a1,a2);}
static inline S lo_fold_rax_h(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_fold_rax_h])(t,a0,a1);}
static inline S lo_fop(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_fop])(t,a0,a1);}
static inline S lo_fop2(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_fop2])(t,a0,a1,a2);}
static inline S lo_fop3(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fop3])(t,a0);}
static inline S lo_frame_wipe(U *t){return ((S (*)(U*))(U)t[LF_frame_wipe])(t);}
static inline S lo_fsem_build(U *t){return ((S (*)(U*))(U)t[LF_fsem_build])(t);}
static inline S lo_fsem_mark_str(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fsem_mark_str])(t,a0);}
static inline S lo_fsem_put(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_fsem_put])(t,a0,a1,a2,a3);}
static inline S lo_fsem_slot(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fsem_slot])(t,a0);}
static inline S lo_fuse_cmp(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_fuse_cmp])(t,a0,a1);}
static inline S lo_fuse_cmp_operands(U *t, S a0, S a1, S a2, S a3, S a4, S a5){return ((S (*)(U*,S,S,S,S,S,S))(U)t[LF_fuse_cmp_operands])(t,a0,a1,a2,a3,a4,a5);}
static inline S lo_fuse_jcc(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_fuse_jcc])(t,a0,a1);}
static inline S lo_fuse_operand(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_fuse_operand])(t,a0,a1,a2,a3);}
static inline S lo_fx_assign_parts(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fx_assign_parts])(t,a0);}
static inline S lo_fx_binop(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fx_binop])(t,a0);}
static inline S lo_fx_canon1_xmm(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fx_canon1_xmm])(t,a0);}
static inline S lo_fx_canon1_xmm2(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_fx_canon1_xmm2])(t,a0,a1);}
static inline S lo_fx_canon_xmm(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_fx_canon_xmm])(t,a0,a1,a2);}
static inline S lo_fx_canon_xmm2(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_fx_canon_xmm2])(t,a0,a1,a2,a3);}
static inline S lo_fx_collect(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_fx_collect])(t,a0,a1);}
static inline S lo_fx_cvt_bits(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fx_cvt_bits])(t,a0);}
static inline S lo_fx_emit(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_fx_emit])(t,a0,a1);}
static inline S lo_fx_emit_fromi(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_fx_emit_fromi])(t,a0,a1);}
static inline S lo_fx_emit_ir(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_fx_emit_ir])(t,a0,a1,a2,a3);}
static inline S lo_fx_flit(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fx_flit])(t,a0);}
static inline S lo_fx_leaf_ok(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fx_leaf_ok])(t,a0);}
static inline S lo_fx_leaf_rax(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fx_leaf_rax])(t,a0);}
static inline S lo_fx_lp1(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fx_lp1])(t,a0);}
static inline S lo_fx_movaps(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_fx_movaps])(t,a0,a1);}
static inline S lo_fx_movq_gx(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_fx_movq_gx])(t,a0,a1);}
static inline S lo_fx_movq_rx(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fx_movq_rx])(t,a0);}
static inline S lo_fx_movq_xr(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fx_movq_xr])(t,a0);}
static inline S lo_fx_ok(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_fx_ok])(t,a0,a1);}
static inline S lo_fx_ok_ir(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_fx_ok_ir])(t,a0,a1,a2,a3);}
static inline S lo_fx_opc(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fx_opc])(t,a0);}
static inline S lo_fx_opsd(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_fx_opsd])(t,a0,a1,a2);}
static inline S lo_fx_parse(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fx_parse])(t,a0);}
static inline S lo_fx_region_stmt(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fx_region_stmt])(t,a0);}
static inline S lo_fx_scan(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fx_scan])(t,a0);}
static inline S lo_fx_tree_ir(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_fx_tree_ir])(t,a0,a1,a2);}
static inline S lo_fx_var_add(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fx_var_add])(t,a0);}
static inline S lo_fx_var_idx(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fx_var_idx])(t,a0);}
static inline S lo_fxb_add_line(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fxb_add_line])(t,a0);}
static inline S lo_fxb_add_tree(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_fxb_add_tree])(t,a0,a1);}
static inline S lo_fxl_parse_marker(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_fxl_parse_marker])(t,a0);}
static inline S lo_gn_build(U *t){return ((S (*)(U*))(U)t[LF_gn_build])(t);}
static inline S lo_gn_lookup(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_gn_lookup])(t,a0);}
static inline S lo_gn_sync(U *t){return ((S (*)(U*))(U)t[LF_gn_sync])(t);}
static inline S lo_here(U *t){return ((S (*)(U*))(U)t[LF_here])(t);}
static inline S lo_hexval(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_hexval])(t,a0);}
static inline S lo_homereg(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_homereg])(t,a0);}
static inline S lo_i2s(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_i2s])(t,a0);}
static inline S lo_idiv_reg(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_idiv_reg])(t,a0);}
static inline S lo_ik_cached(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_ik_cached])(t,a0);}
static inline S lo_ilt_build(U *t){return ((S (*)(U*))(U)t[LF_ilt_build])(t);}
static inline S lo_ilt_sync(U *t){return ((S (*)(U*))(U)t[LF_ilt_sync])(t);}
static inline S lo_imul_rax_rcx(U *t){return ((S (*)(U*))(U)t[LF_imul_rax_rcx])(t);}
static inline S lo_imul_rax_reg(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_imul_rax_reg])(t,a0);}
static inline S lo_imul_rax_reg_imm(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_imul_rax_reg_imm])(t,a0,a1);}
static inline S lo_inc_span_hash(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_inc_span_hash])(t,a0,a1,a2);}
static inline S lo_inc_var(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_inc_var])(t,a0);}
static inline S lo_indent_of(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_indent_of])(t,a0);}
static inline S lo_inl2_lmeas(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_inl2_lmeas])(t,a0);}
static inline S lo_inl2_lnum(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_inl2_lnum])(t,a0);}
static inline S lo_inl2_lp(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_inl2_lp])(t,a0);}
static inline S lo_inl2_lsum(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_inl2_lsum])(t,a0);}
static inline S lo_inl_itos(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_inl_itos])(t,a0);}
static inline S lo_inl_lookup(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_inl_lookup])(t,a0);}
static inline S lo_inl_put(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_inl_put])(t,a0,a1,a2);}
static inline S lo_inl_site_present(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_inl_site_present])(t,a0);}
static inline S lo_inl_trivial(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_inl_trivial])(t,a0);}
static inline S lo_inl_try_add(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_inl_try_add])(t,a0,a1);}
static inline S lo_inl_try_add_ml(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_inl_try_add_ml])(t,a0);}
static inline S lo_inl_wordop(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_inl_wordop])(t,a0);}
static inline S lo_intern(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_intern])(t,a0);}
static inline S lo_intern_ensure(U *t){return ((S (*)(U*))(U)t[LF_intern_ensure])(t);}
static inline S lo_intern_fast_do(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_intern_fast_do])(t,a0);}
static inline S lo_intern_grow(U *t){return ((S (*)(U*))(U)t[LF_intern_grow])(t);}
static inline S lo_intern_kid(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_intern_kid])(t,a0);}
static inline S lo_intern_kid_full(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_intern_kid_full])(t,a0);}
static inline S lo_intern_kid_h(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_intern_kid_h])(t,a0,a1,a2);}
static inline S lo_intern_kid_n(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_intern_kid_n])(t,a0,a1);}
static inline S lo_intern_kid_n_full(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_intern_kid_n_full])(t,a0,a1);}
static inline S lo_intern_nz(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_intern_nz])(t,a0);}
static inline S lo_is_imm(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_is_imm])(t,a0);}
static inline S lo_is_imm_n(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_is_imm_n])(t,a0,a1);}
static inline S lo_is_lit(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_is_lit])(t,a0);}
static inline S lo_is_mac(U *t){return ((S (*)(U*))(U)t[LF_is_mac])(t);}
static inline S lo_is_rel(U *t){return ((S (*)(U*))(U)t[LF_is_rel])(t);}
static inline S lo_is_task_hdr(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_is_task_hdr])(t,a0);}
static inline S lo_ix_find(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_ix_find])(t,a0,a1);}
static inline S lo_ix_name_ok(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_ix_name_ok])(t,a0);}
static inline S lo_j_abv(U *t){return ((S (*)(U*))(U)t[LF_j_abv])(t);}
static inline S lo_j_par(U *t){return ((S (*)(U*))(U)t[LF_j_par])(t);}
static inline S lo_jae(U *t){return ((S (*)(U*))(U)t[LF_jae])(t);}
static inline S lo_jb(U *t){return ((S (*)(U*))(U)t[LF_jb])(t);}
static inline S lo_jg(U *t){return ((S (*)(U*))(U)t[LF_jg])(t);}
static inline S lo_jge(U *t){return ((S (*)(U*))(U)t[LF_jge])(t);}
static inline S lo_jl(U *t){return ((S (*)(U*))(U)t[LF_jl])(t);}
static inline S lo_jle(U *t){return ((S (*)(U*))(U)t[LF_jle])(t);}
static inline S lo_jmp(U *t){return ((S (*)(U*))(U)t[LF_jmp])(t);}
static inline S lo_jne(U *t){return ((S (*)(U*))(U)t[LF_jne])(t);}
static inline S lo_jnp(U *t){return ((S (*)(U*))(U)t[LF_jnp])(t);}
static inline S lo_jnz(U *t){return ((S (*)(U*))(U)t[LF_jnz])(t);}
static inline S lo_join(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_join])(t,a0,a1);}
static inline S lo_jz(U *t){return ((S (*)(U*))(U)t[LF_jz])(t);}
static inline S lo_kg_tbl_g(U *t){return ((S (*)(U*))(U)t[LF_kg_tbl_g])(t);}
static inline S lo_kgrow_pool(U *t){return ((S (*)(U*))(U)t[LF_kgrow_pool])(t);}
static inline S lo_kid_init(U *t){return ((S (*)(U*))(U)t[LF_kid_init])(t);}
static inline S lo_lea_ok(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_lea_ok])(t,a0);}
static inline S lo_leaf8_scan(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_leaf8_scan])(t,a0);}
static inline S lo_leave(U *t){return ((S (*)(U*))(U)t[LF_leave])(t);}
static inline S lo_leave_reload(U *t){return ((S (*)(U*))(U)t[LF_leave_reload])(t);}
static inline S lo_length(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_length])(t,a0);}
static inline S lo_letter(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_letter])(t,a0,a1);}
static inline S lo_lh_alloc(U *t){return ((S (*)(U*))(U)t[LF_lh_alloc])(t);}
static inline S lo_lh_grow(U *t){return ((S (*)(U*))(U)t[LF_lh_grow])(t);}
static inline S lo_lim_source_const(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_lim_source_const])(t,a0,a1,a2);}
static inline S lo_lines_join(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_lines_join])(t,a0);}
static inline S lo_lines_of(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_lines_of])(t,a0);}
static inline S lo_lines_of_fast(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_lines_of_fast])(t,a0);}
static inline S lo_list_idx(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_list_idx])(t,a0,a1);}
static inline S lo_list_reuse(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_list_reuse])(t,a0);}
static inline S lo_lit_expr_len(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_lit_expr_len])(t,a0);}
static inline S lo_lit_len(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_lit_len])(t,a0);}
static inline S lo_load_file(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_load_file])(t,a0);}
static inline S lo_load_glob(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_load_glob])(t,a0);}
static inline S lo_load_loc(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_load_loc])(t,a0);}
static inline S lo_loadv(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_loadv])(t,a0);}
static inline S lo_loadv_rcx(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_loadv_rcx])(t,a0);}
static inline S lo_loadv_rdi(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_loadv_rdi])(t,a0);}
static inline S lo_loadv_rdx(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_loadv_rdx])(t,a0);}
static inline S lo_loadv_rsi(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_loadv_rsi])(t,a0);}
static inline S lo_loc_off(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_loc_off])(t,a0);}
static inline S lo_look(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_look])(t,a0,a1);}
static inline S lo_lsh_find_full(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_lsh_find_full])(t,a0);}
static inline S lo_lsh_reset(U *t){return ((S (*)(U*))(U)t[LF_lsh_reset])(t);}
static inline S lo_lsha2(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_lsha2])(t,a0);}
static inline S lo_lshf2(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_lshf2])(t,a0);}
static inline S lo_main(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_main])(t,a0,a1);}
static inline S lo_mark(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_mark])(t,a0);}
static inline S lo_mark_fn_str(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_mark_fn_str])(t,a0);}
static inline S lo_mark_str(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_mark_str])(t,a0);}
static inline S lo_mem_peek_byte(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_mem_peek_byte])(t,a0,a1);}
static inline S lo_mem_poke_byte_imm(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_mem_poke_byte_imm])(t,a0,a1,a2);}
static inline S lo_mem_poke_byte_reg(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_mem_poke_byte_reg])(t,a0,a1,a2);}
static inline S lo_mem_scaled(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_mem_scaled])(t,a0);}
static inline S lo_memabs_scaled(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_memabs_scaled])(t,a0);}
static inline S lo_ml_calls_ok(U *t){return ((S (*)(U*))(U)t[LF_ml_calls_ok])(t);}
static inline S lo_ml_collect(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_ml_collect])(t,a0);}
static inline S lo_ml_collect_cached(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_ml_collect_cached])(t,a0);}
static inline S lo_ml_lookup(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_ml_lookup])(t,a0);}
static inline S lo_ml_rename(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_ml_rename])(t,a0,a1);}
static inline S lo_ml_validate_expr(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_ml_validate_expr])(t,a0,a1);}
static inline S lo_mlc_tab_ensure(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_mlc_tab_ensure])(t,a0);}
static inline S lo_mlt_build(U *t){return ((S (*)(U*))(U)t[LF_mlt_build])(t);}
static inline S lo_mlt_sync(U *t){return ((S (*)(U*))(U)t[LF_mlt_sync])(t);}
static inline S lo_mov_rax_rcx(U *t){return ((S (*)(U*))(U)t[LF_mov_rax_rcx])(t);}
static inline S lo_mov_rax_rdi(U *t){return ((S (*)(U*))(U)t[LF_mov_rax_rdi])(t);}
static inline S lo_mov_rcx_rax(U *t){return ((S (*)(U*))(U)t[LF_mov_rcx_rax])(t);}
static inline S lo_mov_rcx_reg(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_mov_rcx_reg])(t,a0);}
static inline S lo_mov_rdi_rax(U *t){return ((S (*)(U*))(U)t[LF_mov_rdi_rax])(t);}
static inline S lo_mov_rsi_rax(U *t){return ((S (*)(U*))(U)t[LF_mov_rsi_rax])(t);}
static inline S lo_name_ok(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_name_ok])(t,a0);}
static inline S lo_native_blob_open(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_native_blob_open])(t,a0);}
static inline S lo_native_blob_read(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_native_blob_read])(t,a0,a1);}
static inline S lo_next_evt(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_next_evt])(t,a0,a1,a2);}
static inline S lo_nhash(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_nhash])(t,a0);}
static inline S lo_nind(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_nind])(t,a0);}
static inline S lo_nl_prep(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_nl_prep])(t,a0);}
static inline S lo_nm_lookup(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_nm_lookup])(t,a0);}
static inline S lo_nmt_build(U *t){return ((S (*)(U*))(U)t[LF_nmt_build])(t);}
static inline S lo_nmt_sync(U *t){return ((S (*)(U*))(U)t[LF_nmt_sync])(t);}
static inline S lo_now_ns(U *t){return ((S (*)(U*))(U)t[LF_now_ns])(t);}
static inline S lo_num_of(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_num_of])(t,a0);}
static inline S lo_num_of_n(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_num_of_n])(t,a0,a1);}
static inline S lo_oc_here(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_oc_here])(t,a0);}
static inline S lo_ocget(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_ocget])(t,a0);}
static inline S lo_ocgrow(U *t){return ((S (*)(U*))(U)t[LF_ocgrow])(t);}
static inline S lo_ocput(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_ocput])(t,a0);}
static inline S lo_ocput2(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_ocput2])(t,a0,a1);}
static inline S lo_ocset(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_ocset])(t,a0,a1);}
static inline S lo_op_low3(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_op_low3])(t,a0);}
static inline S lo_op_rex_b(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_op_rex_b])(t,a0);}
static inline S lo_op_rex_r(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_op_rex_r])(t,a0);}
static inline S lo_or_rax_reg(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_or_rax_reg])(t,a0);}
static inline S lo_par_cores(U *t){return ((S (*)(U*))(U)t[LF_par_cores])(t);}
static inline S lo_par_dup_log(U *t){return ((S (*)(U*))(U)t[LF_par_dup_log])(t);}
static inline S lo_par_export(U *t){return ((S (*)(U*))(U)t[LF_par_export])(t);}
static inline S lo_par_intern(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_par_intern])(t,a0);}
static inline S lo_par_merge(U *t){return ((S (*)(U*))(U)t[LF_par_merge])(t);}
static inline S lo_par_pkstr(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_par_pkstr])(t,a0);}
static inline S lo_par_sentry(U *t){return ((S (*)(U*))(U)t[LF_par_sentry])(t);}
static inline S lo_par_setup(U *t){return ((S (*)(U*))(U)t[LF_par_setup])(t);}
static inline S lo_par_sig_calc(U *t){return ((S (*)(U*))(U)t[LF_par_sig_calc])(t);}
static inline S lo_par_slen(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_par_slen])(t,a0);}
static inline S lo_par_wraw(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_par_wraw])(t,a0,a1,a2,a3);}
static inline S lo_par_wsseg(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_par_wsseg])(t,a0,a1,a2,a3);}
static inline S lo_par_wstr(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_par_wstr])(t,a0,a1);}
static inline S lo_parse_sq(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_parse_sq])(t,a0);}
static inline S lo_parse_sq_n(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_parse_sq_n])(t,a0,a1);}
static inline S lo_patch(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_patch])(t,a0);}
static inline S lo_pd_eqr(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_pd_eqr])(t,a0,a1,a2,a3);}
static inline S lo_pd_isroot(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_pd_isroot])(t,a0);}
static inline S lo_pd_lines_result(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_pd_lines_result])(t,a0,a1);}
static inline S lo_pd_load_xtra(U *t){return ((S (*)(U*))(U)t[LF_pd_load_xtra])(t);}
static inline S lo_pd_mkrtab(U *t){return ((S (*)(U*))(U)t[LF_pd_mkrtab])(t);}
static inline S lo_pd_mktab(U *t){return ((S (*)(U*))(U)t[LF_pd_mktab])(t);}
static inline S lo_pd_probe(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_pd_probe])(t,a0,a1,a2,a3);}
static inline S lo_pd_put(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_pd_put])(t,a0,a1);}
static inline S lo_pd_radd(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_pd_radd])(t,a0);}
static inline S lo_pd_scan_line(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_pd_scan_line])(t,a0,a1);}
static inline S lo_pd_u_has(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_pd_u_has])(t,a0);}
static inline S lo_pd_u_put(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_pd_u_put])(t,a0);}
static inline S lo_pe0(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_pe0])(t,a0,a1,a2,a3);}
static inline S lo_pe1(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_pe1])(t,a0,a1,a2,a3);}
static inline S lo_peek_home(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_peek_home])(t,a0);}
static inline S lo_peek_rax_h(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_peek_rax_h])(t,a0);}
static inline S lo_peek_reg_h(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_peek_reg_h])(t,a0,a1);}
static inline S lo_pf_movb(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_pf_movb])(t,a0);}
static inline S lo_pf_movdqu(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_pf_movdqu])(t,a0);}
static inline S lo_pic_in(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_pic_in])(t,a0,a1);}
static inline S lo_pic_io(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_pic_io])(t,a0,a1,a2);}
static inline S lo_pk_sync(U *t){return ((S (*)(U*))(U)t[LF_pk_sync])(t);}
static inline S lo_pkacc(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_pkacc])(t,a0,a1,a2);}
static inline S lo_pkpeek(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_pkpeek])(t,a0);}
static inline S lo_pkpeek_n(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_pkpeek_n])(t,a0,a1);}
static inline S lo_plain_name(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_plain_name])(t,a0);}
static inline S lo_plain_name_n(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_plain_name_n])(t,a0,a1);}
static inline S lo_plat_canary(U *t){return ((S (*)(U*))(U)t[LF_plat_canary])(t);}
static inline S lo_plat_used(U *t){return ((S (*)(U*))(U)t[LF_plat_used])(t);}
static inline S lo_plog_cset(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_plog_cset])(t,a0,a1);}
static inline S lo_plog_h0(U *t){return ((S (*)(U*))(U)t[LF_plog_h0])(t);}
static inline S lo_plog_h1(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_plog_h1])(t,a0);}
static inline S lo_plog_kn(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_plog_kn])(t,a0,a1);}
static inline S lo_plog_mark(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_plog_mark])(t,a0);}
static inline S lo_plog_str(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_plog_str])(t,a0,a1);}
static inline S lo_pm_apply(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_pm_apply])(t,a0,a1,a2,a3);}
static inline S lo_pm_commit(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_pm_commit])(t,a0,a1,a2,a3);}
static inline S lo_pm_copy(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_pm_copy])(t,a0,a1,a2);}
static inline S lo_pm_dbg(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_pm_dbg])(t,a0);}
static inline S lo_pm_dbg3(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_pm_dbg3])(t,a0,a1);}
static inline S lo_pm_flush_all(U *t){return ((S (*)(U*))(U)t[LF_pm_flush_all])(t);}
static inline S lo_pm_flush_globs(U *t){return ((S (*)(U*))(U)t[LF_pm_flush_globs])(t);}
static inline S lo_pm_flush_name(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_pm_flush_name])(t,a0);}
static inline S lo_pm_import_patches(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_pm_import_patches])(t,a0,a1,a2,a3);}
static inline S lo_pm_init(U *t){return ((S (*)(U*))(U)t[LF_pm_init])(t);}
static inline S lo_pm_ms(U *t){return ((S (*)(U*))(U)t[LF_pm_ms])(t);}
static inline S lo_pm_name_read(U *t){return ((S (*)(U*))(U)t[LF_pm_name_read])(t);}
static inline S lo_pm_note3(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_pm_note3])(t,a0,a1);}
static inline S lo_poke2(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_poke2])(t,a0,a1,a2);}
static inline S lo_poke4(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_poke4])(t,a0,a1,a2);}
static inline S lo_poke8(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_poke8])(t,a0,a1,a2);}
static inline S lo_pop_rax(U *t){return ((S (*)(U*))(U)t[LF_pop_rax])(t);}
static inline S lo_popblk(U *t){return ((S (*)(U*))(U)t[LF_popblk])(t);}
static inline S lo_prep_main(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_prep_main])(t,a0,a1,a2);}
static inline S lo_print_const(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_print_const])(t,a0);}
static inline S lo_prof_capture(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_prof_capture])(t,a0,a1);}
static inline S lo_prof_emit(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_prof_emit])(t,a0,a1);}
static inline S lo_prof_emit_n(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_prof_emit_n])(t,a0,a1);}
static inline S lo_prof_key(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_prof_key])(t,a0);}
static inline S lo_prof_report(U *t){return ((S (*)(U*))(U)t[LF_prof_report])(t);}
static inline S lo_prof_strlen_stub(U *t){return ((S (*)(U*))(U)t[LF_prof_strlen_stub])(t);}
static inline S lo_prof_value(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_prof_value])(t,a0);}
static inline S lo_prolog(U *t){return ((S (*)(U*))(U)t[LF_prolog])(t);}
static inline S lo_prune_dead(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_prune_dead])(t,a0,a1,a2);}
static inline S lo_pu_find_use(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_pu_find_use])(t,a0,a1,a2);}
static inline S lo_pu_nl(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_pu_nl])(t,a0,a1,a2);}
static inline S lo_pull_uses(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_pull_uses])(t,a0);}
static inline S lo_pure_mul_atom(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_pure_mul_atom])(t,a0);}
static inline S lo_pure_mul_term(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_pure_mul_term])(t,a0);}
static inline S lo_push_rax(U *t){return ((S (*)(U*))(U)t[LF_push_rax])(t);}
static inline S lo_put(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_put])(t,a0,a1);}
static inline S lo_qualify(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_qualify])(t,a0,a1);}
static inline S lo_raw_blob_size(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_raw_blob_size])(t,a0);}
static inline S lo_raw_emitter_blob(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_raw_emitter_blob])(t,a0,a1,a2,a3);}
static inline S lo_raw_emitter_load_global(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_raw_emitter_load_global])(t,a0,a1);}
static inline S lo_raw_emitter_plan(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_raw_emitter_plan])(t,a0);}
static inline S lo_raw_emitter_try(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_raw_emitter_try])(t,a0);}
static inline S lo_raw_scaled(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_raw_scaled])(t,a0);}
static inline S lo_rax_imm(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_rax_imm])(t,a0);}
static inline S lo_rax_mac(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_rax_mac])(t,a0);}
static inline S lo_rax_str(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_rax_str])(t,a0);}
static inline S lo_rax_wide(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_rax_wide])(t,a0);}
static inline S lo_rcx_imm(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_rcx_imm])(t,a0);}
static inline S lo_rdi_imm(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_rdi_imm])(t,a0);}
static inline S lo_regslot2(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_regslot2])(t,a0);}
static inline S lo_ren_word(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_ren_word])(t,a0,a1,a2);}
static inline S lo_repl(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_repl])(t,a0,a1,a2);}
static inline S lo_repl_do(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_repl_do])(t,a0,a1,a2);}
static inline S lo_restores(U *t){return ((S (*)(U*))(U)t[LF_restores])(t);}
static inline S lo_ret(U *t){return ((S (*)(U*))(U)t[LF_ret])(t);}
static inline S lo_rexx(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_rexx])(t,a0);}
static inline S lo_rhs_pure(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_rhs_pure])(t,a0);}
static inline S lo_rp_arg_str(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_rp_arg_str])(t,a0,a1);}
static inline S lo_rp_atom_ok(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_rp_atom_ok])(t,a0);}
static inline S lo_rp_is_assign(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_rp_is_assign])(t,a0,a1);}
static inline S lo_rp_scan(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_rp_scan])(t,a0);}
static inline S lo_rp_type_of(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_rp_type_of])(t,a0,a1,a2,a3);}
static inline S lo_rpp_repeat_prepass(U *t){return ((S (*)(U*))(U)t[LF_rpp_repeat_prepass])(t);}
static inline S lo_rpx_dec(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_rpx_dec])(t,a0);}
static inline S lo_rpx_nonspace(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_rpx_nonspace])(t,a0);}
static inline S lo_rt_splice_all(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_rt_splice_all])(t,a0,a1,a2);}
static inline S lo_run_exec(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_run_exec])(t,a0,a1,a2);}
static inline S lo_run_prog(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_run_prog])(t,a0,a1,a2);}
static inline S lo_sc_allowed(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_sc_allowed])(t,a0);}
static inline S lo_sc_balanced(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_sc_balanced])(t,a0,a1);}
static inline S lo_sc_commut(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_sc_commut])(t,a0);}
static inline S lo_sc_disp(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_sc_disp])(t,a0);}
static inline S lo_sc_emit_op(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_sc_emit_op])(t,a0,a1);}
static inline S lo_sc_emit_op_imm(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_sc_emit_op_imm])(t,a0,a1,a2);}
static inline S lo_sc_rcx(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_sc_rcx])(t,a0);}
static inline S lo_scaled_rdx(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_scaled_rdx])(t,a0);}
static inline S lo_scaled_rsi(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_scaled_rsi])(t,a0);}
static inline S lo_scaled_shape(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_scaled_shape])(t,a0);}
static inline S lo_scut(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_scut])(t,a0,a1,a2);}
static inline S lo_scutr(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_scutr])(t,a0,a1);}
static inline S lo_seed_str_fns(U *t){return ((S (*)(U*))(U)t[LF_seed_str_fns])(t);}
static inline S lo_sel_ccb(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_sel_ccb])(t,a0);}
static inline S lo_sel_ccswap(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_sel_ccswap])(t,a0);}
static inline S lo_sel_emit(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_sel_emit])(t,a0,a1,a2);}
static inline S lo_sel_emit_cmp(U *t){return ((S (*)(U*))(U)t[LF_sel_emit_cmp])(t);}
static inline S lo_sel_fast(U *t){return ((S (*)(U*))(U)t[LF_sel_fast])(t);}
static inline S lo_sel_lo3(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_sel_lo3])(t,a0);}
static inline S lo_sel_oper(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_sel_oper])(t,a0);}
static inline S lo_sel_val(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_sel_val])(t,a0);}
static inline S lo_set_add(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_set_add])(t,a0,a1,a2);}
static inline S lo_set_h(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_set_h])(t,a0);}
static inline S lo_set_has(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_set_has])(t,a0,a1,a2);}
static inline S lo_setcc(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_setcc])(t,a0);}
static inline S lo_setcc_k(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_setcc_k])(t,a0);}
static inline S lo_sf_build(U *t){return ((S (*)(U*))(U)t[LF_sf_build])(t);}
static inline S lo_sf_lookup(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_sf_lookup])(t,a0);}
static inline S lo_sf_sync(U *t){return ((S (*)(U*))(U)t[LF_sf_sync])(t);}
static inline S lo_sg_cat3(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_sg_cat3])(t,a0,a1,a2);}
static inline S lo_sg_cat6(U *t, S a0, S a1, S a2, S a3, S a4, S a5){return ((S (*)(U*,S,S,S,S,S,S))(U)t[LF_sg_cat6])(t,a0,a1,a2,a3,a4,a5);}
static inline S lo_sg_ind(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_sg_ind])(t,a0);}
static inline S lo_sg_len(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_sg_len])(t,a0);}
static inline S lo_sg_lookup(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_sg_lookup])(t,a0);}
static inline S lo_sg_match(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_sg_match])(t,a0,a1,a2);}
static inline S lo_sg_match_n(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_sg_match_n])(t,a0,a1,a2,a3);}
static inline S lo_sg_text(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_sg_text])(t,a0);}
static inline S lo_sg_toks(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_sg_toks])(t,a0);}
static inline S lo_sgt_build(U *t){return ((S (*)(U*))(U)t[LF_sgt_build])(t);}
static inline S lo_sgt_sync(U *t){return ((S (*)(U*))(U)t[LF_sgt_sync])(t);}
static inline S lo_si_is_wrap(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_si_is_wrap])(t,a0);}
static inline S lo_si_opk(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_si_opk])(t,a0);}
static inline S lo_si_parse(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_si_parse])(t,a0,a1);}
static inline S lo_si_skip_sp(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_si_skip_sp])(t,a0,a1,a2);}
static inline S lo_si_word_end(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_si_word_end])(t,a0,a1,a2);}
static inline S lo_sibx(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_sibx])(t,a0);}
static inline S lo_skip_body(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_skip_body])(t,a0,a1,a2);}
static inline S lo_slot(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_slot])(t,a0);}
static inline S lo_sp_find_inc(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_sp_find_inc])(t,a0,a1,a2);}
static inline S lo_sp_has_include(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_sp_has_include])(t,a0);}
static inline S lo_sp_hinc_lim(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_sp_hinc_lim])(t,a0,a1);}
static inline S lo_sp_inc_spec(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_sp_inc_spec])(t,a0,a1,a2);}
static inline S lo_sp_lskip(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_sp_lskip])(t,a0);}
static inline S lo_sp_splice_text(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_sp_splice_text])(t,a0,a1);}
static inline S lo_space_make(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_space_make])(t,a0);}
static inline S lo_span_eq(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_span_eq])(t,a0,a1,a2,a3);}
static inline S lo_span_is_peek(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_span_is_peek])(t,a0,a1);}
static inline S lo_span_str(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_span_str])(t,a0,a1);}
static inline S lo_span_suffix(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_span_suffix])(t,a0,a1,a2,a3);}
static inline S lo_span_word(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_span_word])(t,a0,a1,a2,a3);}
static inline S lo_spawn_arg(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_spawn_arg])(t,a0);}
static inline S lo_spawn_emit(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_spawn_emit])(t,a0,a1);}
static inline S lo_spawn_finish(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_spawn_finish])(t,a0);}
static inline S lo_splice_inc(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_splice_inc])(t,a0,a1);}
static inline S lo_split_args(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_split_args])(t,a0,a1);}
static inline S lo_sq_square(U *t){return ((S (*)(U*))(U)t[LF_sq_square])(t);}
static inline S lo_starts(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_starts])(t,a0,a1);}
static inline S lo_stmt(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_stmt])(t,a0);}
static inline S lo_stmt_join_op(U *t){return ((S (*)(U*))(U)t[LF_stmt_join_op])(t);}
static inline S lo_stmt_leave_op(U *t){return ((S (*)(U*))(U)t[LF_stmt_leave_op])(t);}
static inline S lo_store_glob(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_store_glob])(t,a0);}
static inline S lo_store_loc(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_store_loc])(t,a0);}
static inline S lo_store_rdx_h(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_store_rdx_h])(t,a0);}
static inline S lo_storev(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_storev])(t,a0);}
static inline S lo_strip(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_strip])(t,a0);}
static inline S lo_strip_span(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_strip_span])(t,a0);}
static inline S lo_strip_trail(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_strip_trail])(t,a0);}
static inline S lo_stub_diet(U *t){return ((S (*)(U*))(U)t[LF_stub_diet])(t);}
static inline S lo_sub_into(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_sub_into])(t,a0,a1);}
static inline S lo_sub_rax_rcx(U *t){return ((S (*)(U*))(U)t[LF_sub_rax_rcx])(t);}
static inline S lo_sub_rax_reg(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_sub_rax_reg])(t,a0);}
static inline S lo_sub_rax_slot(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_sub_rax_slot])(t,a0);}
static inline S lo_sv_lookup(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_sv_lookup])(t,a0);}
static inline S lo_svt_build(U *t){return ((S (*)(U*))(U)t[LF_svt_build])(t);}
static inline S lo_svt_sync(U *t){return ((S (*)(U*))(U)t[LF_svt_sync])(t);}
static inline S lo_swap_op(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_swap_op])(t,a0);}
static inline S lo_sysc(U *t){return ((S (*)(U*))(U)t[LF_sysc])(t);}
static inline S lo_sysc_raw(U *t){return ((S (*)(U*))(U)t[LF_sysc_raw])(t);}
static inline S lo_take_use(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_take_use])(t,a0,a1);}
static inline S lo_tco_allowed(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_tco_allowed])(t,a0,a1);}
static inline S lo_test_rax(U *t){return ((S (*)(U*))(U)t[LF_test_rax])(t);}
static inline S lo_thread_tail(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_thread_tail])(t,a0);}
static inline S lo_tk_grow(U *t){return ((S (*)(U*))(U)t[LF_tk_grow])(t);}
static inline S lo_tk_is_name(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_tk_is_name])(t,a0);}
static inline S lo_tk_lex(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_tk_lex])(t,a0);}
static inline S lo_tk_push(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_tk_push])(t,a0,a1,a2);}
static inline S lo_topdefs(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_topdefs])(t,a0);}
static inline S lo_try_alloc_imm(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_try_alloc_imm])(t,a0,a1);}
static inline S lo_try_append_while(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_try_append_while])(t,a0,a1,a2,a3);}
static inline S lo_try_bytecount_while(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_try_bytecount_while])(t,a0,a1,a2,a3);}
static inline S lo_try_cat_while(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_try_cat_while])(t,a0,a1,a2,a3);}
static inline S lo_try_count_while(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_try_count_while])(t,a0,a1,a2,a3);}
static inline S lo_try_def_peek(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_try_def_peek])(t,a0,a1);}
static inline S lo_try_fill_while(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_try_fill_while])(t,a0,a1,a2,a3);}
static inline S lo_try_fp_dot(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_try_fp_dot])(t,a0,a1,a2,a3);}
static inline S lo_try_fx_loop(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_try_fx_loop])(t,a0,a1,a2,a3);}
static inline S lo_try_fx_loop_brk(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_try_fx_loop_brk])(t,a0,a1,a2,a3);}
static inline S lo_try_inline_call(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_try_inline_call])(t,a0,a1,a2);}
static inline S lo_try_inline_call_idx(U *t, S a0, S a1, S a2, S a3, S a4){return ((S (*)(U*,S,S,S,S,S))(U)t[LF_try_inline_call_idx])(t,a0,a1,a2,a3,a4);}
static inline S lo_try_inline_pkb(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_try_inline_pkb])(t,a0,a1,a2);}
static inline S lo_try_lea_arg(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_try_lea_arg])(t,a0,a1);}
static inline S lo_try_listsum_while(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_try_listsum_while])(t,a0,a1,a2,a3);}
static inline S lo_try_mem(U *t, S a0, S a1, S a2, S a3, S a4, S a5, S a6){return ((S (*)(U*,S,S,S,S,S,S,S))(U)t[LF_try_mem])(t,a0,a1,a2,a3,a4,a5,a6);}
static inline S lo_try_patfill_while(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_try_patfill_while])(t,a0,a1,a2,a3);}
static inline S lo_try_peekscan_while(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_try_peekscan_while])(t,a0,a1,a2,a3);}
static inline S lo_try_sbss(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_try_sbss])(t,a0,a1);}
static inline S lo_try_scaled_mem(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_try_scaled_mem])(t,a0,a1,a2);}
static inline S lo_try_sel_if(U *t, S a0, S a1, S a2, S a3){return ((S (*)(U*,S,S,S,S))(U)t[LF_try_sel_if])(t,a0,a1,a2,a3);}
static inline S lo_try_self_chain(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_try_self_chain])(t,a0,a1);}
static inline S lo_try_self_infix(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_try_self_infix])(t,a0,a1);}
static inline S lo_try_slot_forms(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_try_slot_forms])(t,a0,a1);}
static inline S lo_try_stmt_inline(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_try_stmt_inline])(t,a0,a1);}
static inline S lo_try_tail_call(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_try_tail_call])(t,a0);}
static inline S lo_twin_idx(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_twin_idx])(t,a0,a1);}
static inline S lo_u_prep(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_u_prep])(t,a0);}
static inline S lo_unesc(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_unesc])(t,a0);}
static inline S lo_use_one(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_use_one])(t,a0);}
static inline S lo_walk_normalized_equal(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_walk_normalized_equal])(t,a0,a1);}
static inline S lo_walk_range(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_walk_range])(t,a0,a1);}
static inline S lo_walk_scratch_push(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_walk_scratch_push])(t,a0,a1);}
static inline S lo_walk_word_view(U *t, S a0, S a1, S a2){return ((S (*)(U*,S,S,S))(U)t[LF_walk_word_view])(t,a0,a1,a2);}
static inline S lo_wbuf_flush(U *t){return ((S (*)(U*))(U)t[LF_wbuf_flush])(t);}
static inline S lo_win_rare(U *t){return ((S (*)(U*))(U)t[LF_win_rare])(t);}
static inline S lo_word_id(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_word_id])(t,a0);}
static inline S lo_word_id_at(U *t, S a0, S a1){return ((S (*)(U*,S,S))(U)t[LF_word_id_at])(t,a0,a1);}
static inline S lo_wordchar(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_wordchar])(t,a0);}
static inline S lo_write_elf(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_write_elf])(t,a0);}
static inline S lo_xor_rax(U *t){return ((S (*)(U*))(U)t[LF_xor_rax])(t);}
static inline S lo_xor_rax_reg(U *t, S a0){return ((S (*)(U*,S))(U)t[LF_xor_rax_reg])(t,a0);}
static inline S lo_zz_g2(U *t){return ((S (*)(U*))(U)t[LF_zz_g2])(t);}
