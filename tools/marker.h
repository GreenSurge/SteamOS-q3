// The list of SteamOS's pieces and the marker in the first 4096 bytes of each. If the file is deleted or moved in Quest OS, a marker is gone.
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#define MAX 4096
static int load(const char *name, unsigned long long *at, unsigned long long *len) {   // how many, or -1
	FILE *f = fopen(name, "r"); int n = 0; if (!f) return -1;
	while (n < MAX && fscanf(f, "%llu %llu", &at[n], &len[n]) == 2) { if (at[n] % 8 || len[n] % 8 || len[n] < 16) { fclose(f); return -1; } n++; }
	n = feof(f) ? n : -1; fclose(f); return n;
}
static uint64_t number(int n, const unsigned long long *at, const unsigned long long *len) {
	uint64_t id = 1469598103934665603ull; for (int i = 0; i < n; i++) { id = (id ^ at[i]) * 1099511628211ull; id = (id ^ len[i]) * 1099511628211ull; } return id;
}
static void marker(char *b, int i, int n, const unsigned long long *at, const unsigned long long *len, uint64_t id) {
	memset(b, 0, 4096);
	snprintf(b, 4096, "Q3-STEAMOS-DISK 1 map %016llx piece %d of %d at %llu length %llu\n", (unsigned long long)id, i, n, at[i], len[i]);
	for (int k = 512; k < 4096; k++) b[k] = (char)(b[k % 100] ^ k ^ i);
}
