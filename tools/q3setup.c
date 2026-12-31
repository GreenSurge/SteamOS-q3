// q3setup: SteamOS's space in Quest OS's storage. Runs in Quest OS as root and only ever writes to the places of FILE.
// Quest OS encrypts everything that goes through its file system, SteamOS reads the bare storage. So SteamOS's disk is written to the
// bare storage too, at the places FILE has there. DISK is the userdata partition.
//   q3setup map FILE                  the pieces of FILE on the disk, "start length" in 512-byte sectors (only reads)
//   q3setup prove MAP FILE DISK       writes test blocks into FILE and looks whether exactly the places of MAP change on DISK
//   q3setup mark MAP FILE DISK        writes the marker into the first 4096 bytes of every piece
//   q3setup write MAP FILE DISK       reads a stream (installer/storage.py) and writes SteamOS's disk, around the markers
//   q3setup read MAP FILE DISK LIST   writes the ranges "offset length" of LIST from SteamOS's disk to the output, to compare them
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdint.h>
#include <sys/ioctl.h>
#include <linux/fs.h>
#include <linux/fiemap.h>
#include "marker.h"
#define PART (1 << 20)
static int all(int f, char *b, size_t left) { while (left) { ssize_t r = read(f, b, left); if (r <= 0) return 1; b += r; left -= r; } return 0; }
static int put(int f, const char *b, size_t left) { while (left) { ssize_t r = write(f, b, left); if (r <= 0) return 1; b += r; left -= r; } return 0; }
static int n; static unsigned long long at[MAX], len[MAX], from[MAX + 1], place[MAX];   // from: on SteamOS's disk, place: on DISK; bytes
static unsigned long long is_at[MAX], is_len[MAX];

static int look(const char *name) {   // where FILE lies now: how many pieces, or -1
	int f = open(name, O_RDONLY), flags = 0, last = 0, k = 0; unsigned long long here = 0;
	if (f < 0 || ioctl(f, FS_IOC_GETFLAGS, &flags)) { perror(name); return -1; }
	if (flags & 0x800) { fprintf(stderr, "the file is encrypted\n"); return -1; }
	struct fiemap *m = malloc(sizeof *m + 512 * sizeof(struct fiemap_extent));
	while (!last) {
		memset(m, 0, sizeof *m); m->fm_start = here; m->fm_length = ~0ull - here; m->fm_extent_count = 512; m->fm_flags = FIEMAP_FLAG_SYNC;
		if (ioctl(f, FS_IOC_FIEMAP, m) || !m->fm_mapped_extents) { fprintf(stderr, "the file has a hole at %llu\n", here); return -1; }
		for (unsigned i = 0; i < m->fm_mapped_extents; i++) {
			struct fiemap_extent *e = &m->fm_extents[i];
			if (e->fe_logical != here || (e->fe_flags & ~(FIEMAP_EXTENT_LAST | FIEMAP_EXTENT_UNWRITTEN))) { fprintf(stderr, "bad piece at %llu, flags %x\n", here, e->fe_flags); return -1; }
			if (k && is_at[k - 1] + is_len[k - 1] == e->fe_physical / 512) is_len[k - 1] += e->fe_length / 512;
			else { if (k == MAX) { fprintf(stderr, "the file has too many pieces\n"); return -1; } is_at[k] = e->fe_physical / 512; is_len[k++] = e->fe_length / 512; }
			here += e->fe_length; last = !!(e->fe_flags & FIEMAP_EXTENT_LAST);
		}
	}
	free(m); close(f); return k;
}
static int pieces(const char *name, const char *file) {   // MAP, and only if FILE still lies exactly there
	unsigned long long on = 0;
	n = load(name, at, len); if (n < 1) { fprintf(stderr, "bad map\n"); return 1; }
	if (look(file) != n || memcmp(at, is_at, n * sizeof *at) || memcmp(len, is_len, n * sizeof *len)) { fprintf(stderr, "the file does not lie where the map says\n"); return 1; }
	for (int i = 0; i < n; i++) { from[i] = on; place[i] = at[i] * 512 + 4096; on += len[i] * 512 - 4096; }
	from[n] = on; return 0;
}
static int marked(int d, char *b) {   // are all markers on DISK right?
	uint64_t id = number(n, at, len); char *want = malloc(4096);
	for (int i = 0; i < n; i++) { marker(want, i, n, at, len, id); if (pread(d, b, 4096, at[i] * 512) != 4096 || memcmp(b, want, 4096)) return 0; }
	return 1;
}
// The first and the last block of every piece get content A, then B, then A again, through Quest OS's file system. On the bare storage the
// place has to change from A to B and back to the same bytes. Only a place that belongs to this file does that, encrypted or not.
static int prove(const char *file, int d) {
	int f = open(file, O_RDWR), r = open("/dev/urandom", O_RDONLY); if (f < 0 || r < 0) { perror(file); return 1; }
	int k = 2 * n; char *mine = aligned_alloc(4096, 4096), *seen = aligned_alloc(4096, 3ul * k * 4096), *seed = malloc(16ul * k);
	if (!mine || !seen || !seed || all(r, seed, 16ul * k)) { fprintf(stderr, "no memory\n"); return 1; }
	for (int turn = 0; turn < 3; turn++) {
		unsigned long long in = 0;
		for (int i = 0; i < k; i++) {
			unsigned long long o = i % 2 ? in + len[i / 2] * 512 - 4096 : in; if (i % 2) in += len[i / 2] * 512;
			for (int j = 0; j < 4096; j++) mine[j] = seed[16ul * i + j % 16] ^ (turn % 2 ? 0x5a : 0) ^ (j >> 4);
			if (pwrite(f, mine, 4096, o) != 4096) { perror("write"); return 1; }
		}
		if (fsync(f)) { perror("write"); return 1; }
		for (int i = 0; i < k; i++) if (pread(d, seen + (3ul * i + turn) * 4096, 4096, (at[i / 2] + (i % 2 ? len[i / 2] - 8 : 0)) * 512) != 4096) { perror("read"); return 1; }
	}
	int bad = 0;
	for (int i = 0; i < k; i++) { char *s = seen + 3ul * i * 4096; bad += !memcmp(s, s + 4096, 4096) || memcmp(s, s + 8192, 4096); }
	if (posix_fadvise(f, 0, 0, POSIX_FADV_DONTNEED) || close(f)) { perror(file); return 1; }
	if (bad) { fprintf(stderr, "%d of %d test blocks are not where the map says\n", bad, k); return 1; }
	printf("OK %d test blocks\n", k); return 0;
}
static int move(int f, char *b, unsigned long long o, size_t left, int out) {   // one range of SteamOS's disk, cut at the pieces
	if (o + left < o || o + left > from[n]) { fprintf(stderr, "outside SteamOS's disk: %llu\n", o); return 1; }
	int i = 0; while (o >= from[i + 1]) i++;
	while (left) {
		size_t k = from[i + 1] - o < left ? from[i + 1] - o : left; off_t p = place[i] + (o - from[i]);
		for (size_t d = 0; d < k; ) { ssize_t r = out ? pwrite(f, b + d, k - d, p + d) : pread(f, b + d, k - d, p + d); if (r <= 0) { perror(out ? "write" : "read"); return 1; } d += r; }
		b += k; o += k; left -= k; i++;
	}
	return 0;
}
int main(int c, char **v) {
	if (c == 3 && !strcmp(v[1], "map")) {
		int k = look(v[2]); for (int i = 0; i < k; i++) printf("%llu %llu\n", is_at[i], is_len[i]);
		return k < 1;
	}
	if (c < 5 || pieces(v[2], v[3])) return 2;
	int test = !strcmp(v[1], "prove"), mark = !strcmp(v[1], "mark"), in = !strcmp(v[1], "write"), f = open(v[4], (mark || in ? O_RDWR : O_RDONLY) | O_DIRECT); if (f < 0) { perror(v[4]); return 2; }
	char *b = aligned_alloc(4096, PART);
	if (test) return prove(v[3], f);
	if (mark) {
		uint64_t id = number(n, at, len);
		for (int i = 0; i < n; i++) { marker(b, i, n, at, len, id); if (pwrite(f, b, 4096, place[i] - 4096) != 4096) { perror("write"); return 1; } }
		if (fsync(f)) { perror("write"); return 1; }
		printf("OK %d markers\n", n); return 0;
	}
	if (!marked(f, b)) { fprintf(stderr, "a marker is missing\n"); return 1; }
	if (in) {   // records: offset (8 bytes), length (4 bytes, top bit: only zeros, no data follows), data; the last one has length 0
		unsigned long long sum = 0;
		for (;;) {
			struct __attribute__((packed)) { uint64_t o; uint32_t l; } r;
			if (all(0, (char *)&r, sizeof r)) { fprintf(stderr, "the stream ended too early\n"); return 1; }
			size_t l = r.l & 0x7fffffff; if (!l) { if (r.o != sum) { fprintf(stderr, "bytes are missing\n"); return 1; } break; }
			if (l > PART || r.o % 4096 || l % 4096) { fprintf(stderr, "bad stream\n"); return 1; }
			if (r.l >> 31) memset(b, 0, l); else if (all(0, b, l)) { fprintf(stderr, "the stream ended too early\n"); return 1; }
			if (move(f, b, r.o, l, 1)) return 1;
			sum += l;
		}
		if (fsync(f)) { perror("write"); return 1; }
		printf("OK %llu bytes\n", sum); return 0;
	}
	if (!strcmp(v[1], "read") && c == 6) {
		FILE *l = fopen(v[5], "r"); unsigned long long o, k; if (!l) return 2;
		while (fscanf(l, "%llu %llu", &o, &k) == 2) while (k) { size_t part = k < PART ? k : PART; if (move(f, b, o, part, 0) || put(1, b, part)) return 1; o += part; k -= part; }
		return 0;
	}
	return 2;
}
