// q3disk check|up MAP DISK: SteamOS's disk inside Quest OS's storage. DISK is the userdata partition, it is only read here.
// "check" compares the markers. "up" does too, and only when all are right makes /dev/mapper's "steamos" from the pieces (without the markers).
#define _GNU_SOURCE
#include <stdlib.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <linux/dm-ioctl.h>
#include "marker.h"
static unsigned long long at[MAX], len[MAX];
int main(int c, char **v) {
	if (c != 4 || (strcmp(v[1], "check") && strcmp(v[1], "up"))) return 2;
	int n = load(v[2], at, len); if (n < 1) { puts("bad map"); return 2; }
	int d = open(v[3], O_RDONLY | O_DIRECT); if (d < 0) { perror(v[3]); return 2; }
	uint64_t id = number(n, at, len); char *want = aligned_alloc(4096, 4096), *got = aligned_alloc(4096, 4096);
	int bad = 0; for (int i = 0; i < n; i++) { marker(want, i, n, at, len, id); if (pread(d, got, 4096, at[i] * 512) != 4096 || memcmp(want, got, 4096)) bad++; }
	printf("%d pieces, %d markers wrong, map %016llx\n", n, bad, (unsigned long long)id); if (bad) return 1;
	if (!strcmp(v[1], "check")) return 0;
	struct stat s; fstat(d, &s); size_t size = sizeof(struct dm_ioctl) + n * (sizeof(struct dm_target_spec) + 64); struct dm_ioctl *io = calloc(1, size);
	int m = open("/dev/mapper/control", O_RDWR); if (m < 0) { perror("mapper"); return 2; }
#define FILL(x) memset(io, 0, sizeof *io); io->version[0] = 4; io->data_size = x; io->data_start = sizeof *io; strcpy(io->name, "steamos")
	FILL(size); if (ioctl(m, DM_DEV_CREATE, io)) { perror("create"); return 2; }
	unsigned long long dev = io->dev, where = 0;
	FILL(size); io->target_count = n; char *p = (char *)io + sizeof *io;
	for (int i = 0; i < n; i++) {
		struct dm_target_spec *t = (void *)p; memset(t, 0, sizeof *t); t->sector_start = where; t->length = len[i] - 8; strcpy(t->target_type, "linear");
		char *q = p + sizeof *t; int k = sprintf(q, "%u:%u %llu", major(s.st_rdev), minor(s.st_rdev), at[i] + 8) + 1;
		k = (sizeof *t + k + 7) & ~7; t->next = k; p += k; where += len[i] - 8;
	}
	if (ioctl(m, DM_TABLE_LOAD, io)) { perror("table"); FILL(size); ioctl(m, DM_DEV_REMOVE, io); return 2; }
	FILL(size); if (ioctl(m, DM_DEV_SUSPEND, io)) { perror("start"); return 2; }
	printf("dm-%u %llu sectors\n", minor(dev), where); return 0;
}
