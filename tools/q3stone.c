/* q3stone [seconds|-] [level]: a quiet 440 Hz tone, or with "-" the sound from stdin (48 kHz, stereo, 16 bit), on the Quest 3S
 * speakers, through Qualcomm's libagm from the stock vendor
 * partition (this chip plays nothing until the DSP has its audio graph, and only libagm knows how to load it).
 * Android program: clang --target=aarch64-linux-android30 q3stone.c -llog -lm -ldl
 * The structures are those of agm_api.h (github.com/AudioReach/audioreach-graphmgr). */
#include <android/log.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <math.h>
#include <poll.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#define SPEAKER "TDM-LPAIF_WSA-RX-PRIMARY"   /* resourcemanager_anorak_max98388.xml */
#define SESSION 100

struct media { uint32_t rate, channels, format, data_format; };
struct aif { char name[32]; uint32_t dir; };
struct bufcfg { uint32_t count; size_t size, max_metadata; };

#define F(name) ({ void *f = dlsym(agm, name); if (!f) { printf("no %s\n", name); return 1; } (int (*)())f; })
#define DO(name, ...) do { int r = F(name)(__VA_ARGS__); printf("%s: %d\n", name, r); if (r) return 1; } while (0)

/* Quest 3: louder without higher peaks. Deep bass out (it moves small speakers the most), then a gain, then a limiter: nothing above
 * `top` ever leaves, whatever the gain. /dev/shm/q3sgain holds "gain top" and is read twice a second. top is 0.2 at most (4 % of
 * the amplifiers' power): Meta's own protection measures the speakers' heat, and that part does not run here. */
#define TOP 0.2
static double gain = 0.1, top = 0.1;
static void settings(void)
{
	char t[64]; int f = open("/dev/shm/q3sgain", 0), n; if (f < 0) return;
	n = read(f, t, 63); close(f); if (n <= 0) return; t[n] = 0;
	char *e; double g = strtod(t, &e), p = strtod(e, 0);
	if (g >= 0 && g <= 3) gain = g; if (p >= 0 && p <= TOP) top = p;
}
static void louder(int16_t *pcm, int frames)
{
	static double z[2][2], now; static float x[4096][2];
	/* high-pass, 150 Hz, 48 kHz, second order */
	const double w = 2 * M_PI * 150 / 48000, c = cos(w), al = sin(w) / 1.41421356, a0 = 1 + al, b = (1 + c) / 2 / a0, a1 = -2 * c / a0, a2 = (1 - al) / a0;
	double peak = 1e-6;
	for (int i = 0; i < frames; i++) for (int k = 0; k < 2; k++) {
		double in = pcm[2 * i + k] / 32768.0, y = b * in + z[k][0]; z[k][0] = -2 * b * in - a1 * y + z[k][1]; z[k][1] = b * in - a2 * y;
		x[i][k] = y; if (fabs(y) > peak) peak = fabs(y);
	}
	double want = fmin(gain, top / peak), from = now; if (want > now) want = fmin(want, now + gain / 10);   /* down at once, up in 0.2 s */
	for (int i = 0; i < frames; i++) for (int k = 0; k < 2; k++) {
		double g = i < 96 ? from + (want - from) * i / 96 : want, y = x[i][k] * g; pcm[2 * i + k] = 32767 * fmax(-top, fmin(top, y));
	}
	now = want;
}

/* The built-in microphones, from github.com/jrvr-cs/quest3-steamos (quest3/src/sound.c): three channels with 24 bit from the chip, one channel out
 * into the pipe on descriptor 3. On only while /dev/shm/q3smic exists. Every step that fails is said, the speakers go on without them. */
#define MIC "CODEC_DMA-LPAIF_RXTX-TX-3"
#define MIC_SESSION 101
#define MIC_FRAMES 960
#define MIC_GAIN 8.0f
static void *agm; static int mic_id = -1; static volatile bool mic_on, mic_bad;
static bool mic_asked(void) { return !access("/dev/shm/q3smic", F_OK) && access("/dev/shm/q3smic.bad", F_OK); }   /* .bad: refused once, silent until the next start */
static bool mic_wanted(void) { return mic_id >= 0 && !mic_bad && mic_asked(); }
#define TRY(name, ...) (what = name, f = dlsym(agm, name), f ? ((int (*)())f)(__VA_ARGS__) : -1)
static void *microphone(void *none)
{
	(void)none; const char *what = ""; void *f; uint64_t h = 0; int bad = 0; static const uint32_t ways[3][2] = { { 3, 3 }, { 3, 2 }, { 1, 2 } };
	uint32_t keys[] = { 1, 0xB1000000, 0xB1000009, 0, 0, 0 }, dev[] = { 1, 0xA3000000, 0xA3000004, 0, 0, 0 };
	struct media one = { 48000, 1, 2, 1 }; struct bufcfg buf = { 4, MIC_FRAMES * 2, 0 }; static uint8_t config[1024]; static int16_t pcm[MIC_FRAMES];
	((uint32_t *)config)[0] = 2;   /* direction TX */
	while (read(3, pcm, sizeof(pcm)) > 0) {}   /* what was heard the last time and never taken */
	for (int i = 0; i < 3; i++) {
		struct media chip = { 48000, ways[i][0], ways[i][1], 1 };
		bad = TRY("agm_aif_set_media_config", mic_id, &chip) || TRY("agm_aif_set_metadata", mic_id, (uint32_t)sizeof(dev), dev) || TRY("agm_session_set_metadata", MIC_SESSION, (uint32_t)sizeof(keys), keys)
			|| TRY("agm_session_aif_connect", MIC_SESSION, mic_id, true) || TRY("agm_session_open", MIC_SESSION, 0, &h) || TRY("agm_session_set_config", h, config, &one, &buf) || TRY("agm_session_prepare", h) || TRY("agm_session_start", h);
		if (!bad) { printf("microphone: on, %u channels, format %u\n", chip.channels, chip.format); break; }
		printf("microphone: %s refused, way %d\n", what, i);
		if (h) { TRY("agm_session_stop", h); TRY("agm_session_close", h); h = 0; }
	}
	unsigned long pieces = 0, lost = 0; double power = 0; float before = 0, peak = 0;
	while (!bad && mic_wanted()) {
		size_t c = sizeof(pcm); if (TRY("agm_session_read", h, pcm, &c) || !c) { printf("microphone: refused after %lu pieces\n", pieces); bad = 1; break; }
		for (size_t i = 0; i < c / 2; i++) {   /* the constant part out, then louder with a soft end */
			float x = pcm[i] / 32768.0f, y = x - before; before += y * 0.01f; if (fabsf(y) > peak) peak = fabsf(y); power += y * y;
			y *= MIC_GAIN; pcm[i] = 32000 * (y / sqrtf(1 + y * y));
		}
		if (write(3, pcm, c) != (ssize_t)c) lost++;
		pieces++;
	}
	if (h) { TRY("agm_session_stop", h); TRY("agm_session_close", h); }
	printf("microphone: off after %.1f s, peak %.4f, average %.5f, %lu of %lu pieces not taken\n", pieces / 50.0, peak, pieces ? sqrt(power / (pieces * (double)MIC_FRAMES)) : 0, lost, pieces);
	if (bad) { int f = open("/dev/shm/q3smic.bad", 01 | 0100, 0644); if (f >= 0) close(f); }
	mic_bad = bad; mic_on = false; return NULL;
}
static void look(void) { pthread_t t; if (mic_on || !mic_wanted()) return; mic_on = true; if (pthread_create(&t, NULL, microphone, NULL)) mic_on = false; else pthread_detach(t); }

int main(int argc, char **argv)
{
	double seconds = argc > 1 ? atof(argv[1]) : 1, level = argc > 2 ? atof(argv[2]) : 0.01;   /* 0.01 = -40 dB */
	static struct aif list[256]; static int16_t pcm[480 * 2]; static uint8_t config[1024];
	struct media stream = { 48000, 2, 2, 1 }, speaker = { 48000, 2, 5, 1 };   /* 16 bit in, 32 bit to the amplifiers */
	/* from usecaseKvManager.xml: count, key/value pairs, then no calibration keys and no properties */
	uint32_t what[] = { 2, 0xA1000000, 0xA100000E, 0xAB000000, 1, 0, 0, 0 };   /* low-latency playback, instance 1 */
	uint32_t dev[] = { 1, 0xA2000000, 0xA2000001, 0, 0, 0 };                   /* speaker */
	uint32_t pp[] = { 2, 0xA2000000, 0xA2000001, 0xAC000000, 0xAC000002, 0, 0, 0 };
	struct bufcfg buf = { 6, sizeof(pcm), 0 };   /* 60 ms at most */
	size_t n = 0; uint64_t h = 0; int id = -1; struct timespec a, b;

	bool in = argc > 1 && !strcmp(argv[1], "-");
	/* shortcut: 10 % at most. Quest OS also runs a second stream that measures the speakers' heat; go louder when we have it */
	if (!(level >= 0 && level <= 0.1)) level = 0.1;
	setvbuf(stdout, NULL, _IONBF, 0);
	__android_log_set_logger(__android_log_stderr_logger);
	struct pollfd more = { STDIN_FILENO, POLLIN, 0 };
	if (in) { fcntl(3, F_SETFL, fcntl(3, F_GETFL) | O_NONBLOCK); while (poll(&more, 1, 200) <= 0 && !mic_asked()) {} }   /* the DSP and the amplifiers sleep until there is something to play or to hear */
	agm = dlopen("libagm.so", RTLD_NOW);
	if (!agm) { printf("%s\n", dlerror()); return 1; }

	DO("agm_init");
	F("agm_get_aif_info_list")(NULL, &n);
	if (n > 256) n = 256;
	DO("agm_get_aif_info_list", list, &n);
	for (size_t i = 0; i < n; i++) if (!strcmp(list[i].name, SPEAKER)) id = i; else if (in && !strcmp(list[i].name, MIC)) mic_id = i;
	printf("%zu connections, speaker is %d\n", n, id);
	if (id < 0) return 1;

	DO("agm_aif_set_media_config", id, &speaker);
	DO("agm_aif_set_metadata", id, (uint32_t)sizeof(dev), dev);
	DO("agm_session_set_metadata", SESSION, (uint32_t)sizeof(what), what);
	DO("agm_session_aif_set_metadata", SESSION, id, (uint32_t)sizeof(pp), pp);
	DO("agm_session_aif_connect", SESSION, id, true);
	DO("agm_session_open", SESSION, 0, &h);
	((uint32_t *)config)[0] = 1;   /* direction RX, everything else 0; larger than any version of the struct */
	DO("agm_session_set_config", h, config, &stream, &buf);
	DO("agm_session_prepare", h);
	DO("agm_session_start", h);
	int total = in ? INT32_MAX : seconds * 100, bad = 0, sent = 0, quiet = 0;
	clock_gettime(CLOCK_MONOTONIC, &a);
	for (int n = 0; n < total; n++) {
		if (in && n < 3) memset(pcm, 0, sizeof(pcm));   /* 30 ms in hand, so that a late game is not heard */
		else if (in) {
			memset(pcm, 0, sizeof(pcm));
			/* A stream that ran dry never plays again (each write waits 1 s), so gaps are filled with silence, for 3 s */
			size_t got = 0; ssize_t c = 1;
			while (got < sizeof(pcm) && poll(&more, 1, 25) > 0 && (c = read(STDIN_FILENO, (char *)pcm + got, sizeof(pcm) - got)) > 0) got += c;
			quiet = got ? 0 : quiet + 1; static unsigned count[2]; count[0]++; if (got && got < sizeof(pcm)) count[1]++;   /* pieces, and those with a hole */
			if (n % 25 == 0) { int f = open("/dev/shm/q3sholes", 01 | 0100, 0644); if (f >= 0) { char t[40]; int k = snprintf(t, 40, "%10u %10u\n", count[0], count[1]); write(f, t, k); close(f); } }
			if (c <= 0 || (quiet > 120 && !mic_on)) break;
			if (n % 25 == 0) { settings(); look(); }
			louder(pcm, 480);
		} else for (int i = 0; i < 480; i++) {
			double at = n * 480 + i, end = total * 480.0, fade = fmin(1, fmin(at, end - at) / 2400);
			pcm[2 * i] = pcm[2 * i + 1] = 32767 * level * fade * sin(2 * M_PI * 440 * at / 48000);
		}
		size_t c = sizeof(pcm);
		if (F("agm_session_write")(h, pcm, &c)) bad++;
		sent++;
	}
	clock_gettime(CLOCK_MONOTONIC, &b);
	/* the DSP takes a buffer when one has been played, so this is close to the tone's length (4 buffers of 20 ms less) */
	printf("%d of %d buffers refused, %.2f s of sound went out in %.2f s\n", bad, sent, sent / 100.0,
	       b.tv_sec - a.tv_sec + (b.tv_nsec - a.tv_nsec) / 1e9);
	mic_id = -1; for (int i = 0; mic_on && i < 40; i++) usleep(50000);
	F("agm_session_stop")(h); F("agm_session_close")(h); F("agm_session_aif_connect")(SESSION, id, false); F("agm_deinit")();
	return bad != 0;
}
