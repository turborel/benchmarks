/* Ownership and identity calls succeed without effect, so dpkg and apt run
   as the one mapped root of an unprivileged user namespace, which can own
   no other user's files. Loaded by /etc/ld.so.preload in the rootfs only. */
#define _GNU_SOURCE
#include <sys/types.h>
#include <unistd.h>
#include <grp.h>
int chown(const char *p, uid_t u, gid_t g) { return 0; }
int lchown(const char *p, uid_t u, gid_t g) { return 0; }
int fchown(int f, uid_t u, gid_t g) { return 0; }
int fchownat(int d, const char *p, uid_t u, gid_t g, int fl) { return 0; }
int setuid(uid_t u) { return 0; }
int setgid(gid_t g) { return 0; }
int seteuid(uid_t u) { return 0; }
int setegid(gid_t g) { return 0; }
int setreuid(uid_t a, uid_t b) { return 0; }
int setregid(gid_t a, gid_t b) { return 0; }
int setresuid(uid_t a, uid_t b, uid_t c) { return 0; }
int setresgid(gid_t a, gid_t b, gid_t c) { return 0; }
int setgroups(size_t n, const gid_t *l) { return 0; }
int initgroups(const char *u, gid_t g) { return 0; }
