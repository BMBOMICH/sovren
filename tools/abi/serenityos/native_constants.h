/* Native constants derived from the adjacent pinned Serenity API headers. */
enum {
 SC_accept4=0,
 SC_adjtime=1,
 SC_alarm=2,
 SC_archctl=3,
 SC_anon_create=4,
 SC_annotate_mapping=5,
 SC_bind=6,
 SC_bindmount=7,
 SC_chdir=8,
 SC_chmod=9,
 SC_chown=10,
 SC_clock_gettime=11,
 SC_clock_nanosleep=12,
 SC_clock_getres=13,
 SC_clock_settime=14,
 SC_close=15,
 SC_connect=16,
 SC_copy_mount=17,
 SC_create_inode_watcher=18,
 SC_create_thread=19,
 SC_dbgputstr=20,
 SC_detach_thread=21,
 SC_disown=22,
 SC_dump_backtrace=23,
 SC_dup2=24,
 SC_execve=25,
 SC_exit=26,
 SC_exit_thread=27,
 SC_faccessat=28,
 SC_fchdir=29,
 SC_fchmod=30,
 SC_fchown=31,
 SC_fcntl=32,
 SC_fork=33,
 SC_fstat=34,
 SC_fstatvfs=35,
 SC_fsopen=36,
 SC_fsmount=37,
 SC_fsync=38,
 SC_ftruncate=39,
 SC_futex=40,
 SC_futimens=41,
 SC_get_dir_entries=42,
 SC_get_root_session_id=43,
 SC_get_stack_bounds=44,
 SC_getcwd=45,
 SC_getegid=46,
 SC_geteuid=47,
 SC_getgid=48,
 SC_getgroups=49,
 SC_gethostname=50,
 SC_getkeymap=51,
 SC_getpeername=52,
 SC_getpgid=53,
 SC_getpgrp=54,
 SC_getpid=55,
 SC_getppid=56,
 SC_getrandom=57,
 SC_getresgid=58,
 SC_getresuid=59,
 SC_getrusage=60,
 SC_getsid=61,
 SC_getsockname=62,
 SC_getsockopt=63,
 SC_gettid=64,
 SC_getuid=65,
 SC_inode_watcher_add_watch=66,
 SC_inode_watcher_remove_watch=67,
 SC_ioctl=68,
 SC_join_thread=69,
 SC_kill=70,
 SC_kill_thread=71,
 SC_killpg=72,
 SC_link=73,
 SC_listen=74,
 SC_lseek=75,
 SC_madvise=76,
 SC_map_time_page=77,
 SC_mkdir=78,
 SC_mknod=79,
 SC_mmap=80,
 SC_mprotect=81,
 SC_mremap=82,
 SC_msync=83,
 SC_munmap=84,
 SC_open=85,
 SC_perf_event=86,
 SC_perf_register_string=87,
 SC_pipe=88,
 SC_pledge=89,
 SC_poll=90,
 SC_posix_fallocate=91,
 SC_posix_spawn=92,
 SC_prctl=93,
 SC_profiling_disable=94,
 SC_profiling_enable=95,
 SC_profiling_free_buffer=96,
 SC_ptrace=97,
 SC_purge=98,
 SC_read=99,
 SC_pread=100,
 SC_preadv=101,
 SC_readlink=102,
 SC_realpath=103,
 SC_recvfd=104,
 SC_recvmsg=105,
 SC_rename=106,
 SC_remount=107,
 SC_rmdir=108,
 SC_scheduler_get_parameters=109,
 SC_scheduler_set_parameters=110,
 SC_sendfd=111,
 SC_sendmsg=112,
 SC_set_mmap_name=113,
 SC_setegid=114,
 SC_seteuid=115,
 SC_setgid=116,
 SC_setgroups=117,
 SC_sethostname=118,
 SC_setkeymap=119,
 SC_setpgid=120,
 SC_setregid=121,
 SC_setresgid=122,
 SC_setresuid=123,
 SC_setreuid=124,
 SC_setsid=125,
 SC_setsockopt=126,
 SC_setuid=127,
 SC_shutdown=128,
 SC_sigaction=129,
 SC_sigaltstack=130,
 SC_sigpending=131,
 SC_sigprocmask=132,
 SC_sigreturn=133,
 SC_sigsuspend=134,
 SC_sigtimedwait=135,
 SC_socket=136,
 SC_socketpair=137,
 SC_stat=138,
 SC_statvfs=139,
 SC_symlink=140,
 SC_sync=141,
 SC_sysconf=142,
 SC_times=143,
 SC_umask=144,
 SC_umount=145,
 SC_uname=146,
 SC_unlink=147,
 SC_unshare_create=148,
 SC_unshare_enter=149,
 SC_unshare_open=150,
 SC_unveil=151,
 SC_utime=152,
 SC_utimensat=153,
 SC_waitid=154,
 SC_write=155,
 SC_pwritev=156,
 SC_yield=157,
};
static long long sr_error(long long r) {
 if(r>=0)return r;
 switch(-r) {
 case 1: return -1;
 case 2: return -2;
 case 3: return -3;
 case 4: return -4;
 case 5: return -5;
 case 6: return -6;
 case 7: return -7;
 case 8: return -8;
 case 9: return -9;
 case 10: return -10;
 case 11: return -11;
 case 12: return -12;
 case 13: return -13;
 case 14: return -14;
 case 15: return -15;
 case 16: return -16;
 case 17: return -17;
 case 18: return -18;
 case 19: return -19;
 case 20: return -20;
 case 21: return -21;
 case 22: return -22;
 case 23: return -23;
 case 24: return -24;
 case 25: return -25;
 case 26: return -26;
 case 27: return -27;
 case 28: return -28;
 case 29: return -29;
 case 30: return -30;
 case 31: return -31;
 case 32: return -32;
 case 33: return -34;
 case 34: return -36;
 case 35: return -40;
 case 36: return -75;
 case 37: return -95;
 case 38: return -38;
 case 39: return -38;
 case 40: return -97;
 case 41: return -88;
 case 42: return -98;
 case 43: return -39;
 case 44: return -33;
 case 45: return -111;
 case 46: return -112;
 case 47: return -99;
 case 48: return -106;
 case 49: return -103;
 case 50: return -114;
 case 51: return -104;
 case 52: return -89;
 case 53: return -113;
 case 54: return -84;
 case 55: return -90;
 case 56: return -100;
 case 57: return -101;
 case 58: return -102;
 case 59: return -105;
 case 60: return -37;
 case 61: return -42;
 case 62: return -92;
 case 63: return -107;
 case 64: return -108;
 case 65: return -109;
 case 66: return -94;
 case 67: return -93;
 case 68: return -35;
 case 69: return -110;
 case 70: return -91;
 case 71: return -115;
 case 72: return -38;
 case 73: return -71;
 case 74: return -95;
 case 75: return -96;
 case 76: return -38;
 case 77: return -122;
 case 78: return -131;
 case 79: return -125;
 case 80: return -38;
 case 81: return -116;
 case 82: return -38;
 case 83: return -38;
 default:return -5;
 }
}
