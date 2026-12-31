#ifdef ON_PC
#include "on_pc.h"
#else
#include "small.h"
#endif
#include <drm/drm.h>
#include <drm/drm_mode.h>
#include <drm/drm_fourcc.h>
#include "lens.h"
#include "ring.h"

enum { WIDTH = 4128, HEIGHT = 2208, EYE = WIDTH / 2, STRIPS = 4, STRIP = WIDTH / STRIPS, PER_TANGENT = 1412,
       ACROSS = 1300, DOWN = 800, TOP = -320, RING_TOP = -(RING + TITLE_TOP + TITLE_H) / 2, NOWHERE = 0 };

static int card;
static uint32_t *canvas, *places[2];

static void say(const char *text, ...)
{
	char line[256];
	size_t n = 0;
	va_list more;
	va_start(more, text);
	for (const char *p = text; *p && n < sizeof line - 24; p++) {
		if (*p != '%') {
			line[n++] = *p;
			continue;
		}
		p++;
		if (*p == 's') {
			for (const char *s = va_arg(more, const char *); *s && n < sizeof line - 24; s++)
				line[n++] = *s;
		} else {
			long value = va_arg(more, int);
			char digits[12];
			int k = 0;
			if (value < 0) {
				line[n++] = '-';
				value = -value;
			}
			do
				digits[k++] = '0' + value % 10;
			while (value /= 10);
			while (k)
				line[n++] = digits[--k];
		}
	}
	va_end(more);
	line[n++] = '\n';
	os_write(1, line, n);
}

static int drm(unsigned long request, void *data)
{
	int result;
	do
		result = os_ioctl(card, request, data);
	while (result == -4 || result == -11);
	return result;
}

static uint32_t property(uint32_t object, uint32_t type, const char *name)
{
	uint32_t ids[128];
	uint64_t values[128];
	struct drm_mode_obj_get_properties all = { .props_ptr = (uintptr_t)ids, .prop_values_ptr = (uintptr_t)values, .count_props = 128, .obj_id = object, .obj_type = type };
	if (drm(DRM_IOCTL_MODE_OBJ_GETPROPERTIES, &all) < 0)
		return 0;
	for (uint32_t i = 0; i < all.count_props && i < 128; i++) {
		struct drm_mode_get_property one = { .prop_id = ids[i] };
		if (drm(DRM_IOCTL_MODE_GETPROPERTY, &one) < 0)
			continue;
		int k = 0;
		while (name[k] && name[k] == one.name[k])
			k++;
		if (!name[k] && !one.name[k])
			return ids[i];
	}
	return 0;
}

static float sine(float turn)
{
	turn -= (int)turn;
	float sign = 1;
	if (turn >= 0.5f) {
		turn -= 0.5f;
		sign = -1;
	}
	if (turn > 0.25f)
		turn = 0.5f - turn;
	float x = turn * 6.2831853f, s = x * x;
	return sign * x * (1 - s / 6 * (1 - s / 20 * (1 - s / 42)));
}

/* Everything is drawn on one small canvas around the point straight ahead (black, ring, title, two lines), and each eye's
   screen looks its pixels up there through the lens: places[] says where, in sixteenths of a pixel. */
static uint32_t gray(int part, uint32_t color)
{
	return ((color >> 16 & 255) * part / 255) << 16 | ((color >> 8 & 255) * part / 255) << 8 | (color & 255) * part / 255;
}

static void turn_ring(int step)
{
	static const int base[3] = { 30, 40, 58 }, head[3] = { 150, 214, 255 };
	int front = step % STEPS * 256 / STEPS, left = (ACROSS - RING) / 2;
	for (int i = 0; i < RING * RING; i++) {
		int line = ring_line[i], glow = ring_glow[i];
		if (!line && glow < 2)
			continue;
		int behind = front - ring_angle[i] & 255, bright = ring_tail[behind], soft = ring_soft[behind] * glow / 255 * (255 - line) / 255;
		uint32_t color = 0;
		for (int k = 0; k < 3; k++) {
			int value = line * (base[k] + (head[k] - base[k]) * bright / 255) / 255 + head[k] * soft / 255;
			color = color << 8 | (value > 255 ? 255 : value);
		}
		canvas[(i / RING + RING_TOP - TOP) * ACROSS + left + i % RING] = color;
	}
}

static void write_line(int top, const char *text, uint32_t color)
{
	int wide = 0;
	for (const char *p = text; *p; p++)
		wide += letter_wide[*p - 32];
	int x = (ACROSS - wide) / 2;
	for (const char *p = text; *p; p++) {
		int w = letter_wide[*p - 32];
		const unsigned char *from = letters + letter_at[*p - 32];
		for (int y = 0; y < LETTER_H; y++)
			for (int i = 0; i < w; i++)
				if (from[y * w + i] && x + i >= 0 && x + i < ACROSS)
					canvas[(top - TOP + y) * ACROSS + x + i] = gray(from[y * w + i], color);
		x += w;
	}
}

static void prepare(void)
{
	for (int y = 0; y < TITLE_H; y++)
		for (int x = 0; x < TITLE_W; x++)
			canvas[(RING_TOP + RING + TITLE_TOP - TOP + y) * ACROSS + (ACROSS - TITLE_W) / 2 + x] = gray(title[y * TITLE_W + x], 0xebebeb);
	for (int right_eye = 0; right_eye < 2; right_eye++) {
		float turn = 0.5f + (right_eye ? LENS_TILT : -LENS_TILT), down = sine(turn), across = sine(turn + 0.25f), aside = right_eye ? LENS_SHIFT : -LENS_SHIFT;
		for (int y = 0; y < HEIGHT; y++) {
			float dy = y - HEIGHT / 2 + 0.5f;
			for (int x = 0; x < EYE; x++) {
				float dx = x - EYE / 2 + 0.5f, a = (dx * across + dy * down + aside) / FOCAL_PIXELS, b = (dy * across - dx * down) / FOCAL_PIXELS, r2 = a * a + b * b;
				if (r2 > 1)
					continue;
				float scale = lens_scale(r2) * PER_TANGENT, u = a * scale + ACROSS / 2 - 0.5f, v = b * scale - TOP - 0.5f;
				if (u >= 1 && v >= 1 && u < ACROSS - 2 && v < DOWN - 2)
					places[right_eye][y * EYE + x] = (uint32_t)(u * 16) << 16 | (uint32_t)(v * 16);
			}
		}
	}
}

/* all = 0: only the ring's part of the screens */
static void show(unsigned char *shown, uint32_t pitch, int all)
{
	static int from_x[2], to_x[2], from_y[2], to_y[2], known;
	uint32_t low = (RING_TOP - TOP) * 16, high = (RING_TOP - TOP + RING) * 16, near = (ACROSS - RING) / 2 * 16, far = (ACROSS + RING) / 2 * 16;
	for (int right_eye = 0; right_eye < 2; right_eye++) {
		int left = right_eye ? 0 : EYE;
		if (!known) {
			from_x[right_eye] = EYE;
			from_y[right_eye] = HEIGHT;
		}
		for (int y = all ? 0 : from_y[right_eye]; y < (all ? HEIGHT : to_y[right_eye]); y++) {
			uint32_t *to = (uint32_t *)(shown + (size_t)y * pitch) + left;
			const uint32_t *place = places[right_eye] + (size_t)y * EYE;
			for (int x = all ? 0 : from_x[right_eye]; x < (all ? EYE : to_x[right_eye]); x++) {
				uint32_t at = place[x], u = at >> 16, v = at & 0xffff, color = 0;
				if (at == NOWHERE) {
					if (all)
						to[x] = 0;
					continue;
				}
				if (!known && u >= near && u < far && v >= low && v < high) {
					if (x < from_x[right_eye]) from_x[right_eye] = x;
					if (x >= to_x[right_eye]) to_x[right_eye] = x + 1;
					if (y < from_y[right_eye]) from_y[right_eye] = y;
					to_y[right_eye] = y + 1;
				}
				const uint32_t *four = canvas + (v >> 4) * ACROSS + (u >> 4);
				if (four[0] | four[1] | four[ACROSS] | four[ACROSS + 1]) {
					uint32_t i = u & 15, j = v & 15;
					for (int s = 16; s >= 0; s -= 8)
						color |= (((four[0] >> s & 255) * (16 - i) + (four[1] >> s & 255) * i) * (16 - j) + ((four[ACROSS] >> s & 255) * (16 - i) + (four[ACROSS + 1] >> s & 255) * i) * j + 128) >> 8 << s;
				}
				to[x] = color;
			}
		}
	}
	known = 1;
}

static void text(char lines[2][48])
{
	for (int i = (340 - TOP) * ACROSS; i < DOWN * ACROSS; i++)
		canvas[i] = 0;
	write_line(340, lines[0], 0x96a5b9);
	write_line(400, lines[1], 0x6e7d91);
}

static int message(int folder, char lines[2][48])
{
	static char before[100];
	char now[100];
	for (size_t i = 0; i < sizeof now; i++)
		now[i] = 0;
	int file = os_open_in(folder, "quest3-message", 0);
	if (file < 0)
		return 0;
	long size = os_read(file, now, sizeof now - 1);
	os_close(file);
	int changed = 0;
	for (size_t i = 0; i < sizeof now; i++) {
		changed |= now[i] != before[i];
		before[i] = now[i];
	}
	if (size <= 0 || !changed)
		return 0;
	int row = 0, column = 0;
	for (long i = 0; i < size && row < 2; i++) {
		if (now[i] == '\n') {
			lines[row++][column] = 0;
			column = 0;
		} else if (column < 47) {
			lines[row][column++] = now[i] < 32 || now[i] > 126 ? ' ' : now[i];
		}
	}
	if (row < 2)
		lines[row++][column] = 0;
	if (row < 2)
		lines[row][0] = 0;
	return 1;
}

static int number(const char *path)
{
	char text[16];
	int file = os_open(path, 0), value = 0;
	if (file < 0)
		return -1;
	long size = os_read(file, text, sizeof text);
	os_close(file);
	for (long i = 0; i < size && text[i] >= '0' && text[i] <= '9'; i++)
		value = value * 10 + text[i] - '0';
	return size > 0 ? value : -1;
}

static void brightness(void)
{
	int most = number("/sys/class/backlight/panel0-backlight/max_brightness");
	say("backlight: %d of %d", number("/sys/class/backlight/panel0-backlight/brightness"), most);
	if (most <= 0)
		return;
	char text[12];
	int value = most * 2 / 5, n = 0, k = 0;
	char digits[12];
	do
		digits[k++] = '0' + value % 10;
	while (value /= 10);
	while (k)
		text[n++] = digits[--k];
	int file = os_open("/sys/class/backlight/panel0-backlight/brightness", 1);
	if (file < 0)
		return;
	say("backlight set to 40 percent: %d", (int)os_write(file, text, n));
	os_close(file);
}

struct request {
	uint32_t objects[8], counts[8], properties[64];
	uint64_t values[64];
	int object, total;
	int lost;
};

static void add(struct request *r, uint32_t object, uint32_t type, const char *name, uint64_t value)
{
	uint32_t id = property(object, type, name);
	if (!id) {
		say("object %d has no %s", (int)object, name);
		r->lost++;
		return;
	}
	if (!r->object || r->objects[r->object - 1] != object) {
		r->counts[r->object] = 0;
		r->objects[r->object++] = object;
	}
	r->counts[r->object - 1]++;
	r->properties[r->total] = id;
	r->values[r->total++] = value;
}

static int commit(uint32_t connector, uint32_t crtc, uint32_t mode, uint32_t frame, const uint32_t *planes, uint32_t flags)
{
	struct request r = { .object = 0 };
	add(&r, connector, DRM_MODE_OBJECT_CONNECTOR, "CRTC_ID", crtc);
	add(&r, crtc, DRM_MODE_OBJECT_CRTC, "MODE_ID", mode);
	add(&r, crtc, DRM_MODE_OBJECT_CRTC, "ACTIVE", 1);
	for (int i = 0; i < STRIPS; i++) {
		const struct { const char *name; uint64_t value; } wanted[] = {
			{ "FB_ID", frame }, { "CRTC_ID", crtc },
			{ "SRC_X", (uint64_t)(i * STRIP) << 16 }, { "SRC_Y", 0 }, { "SRC_W", (uint64_t)STRIP << 16 }, { "SRC_H", (uint64_t)HEIGHT << 16 },
			{ "CRTC_X", i * STRIP }, { "CRTC_Y", 0 }, { "CRTC_W", STRIP }, { "CRTC_H", HEIGHT }, { "zpos", 0 },
		};
		for (size_t k = 0; k < sizeof wanted / sizeof *wanted; k++)
			add(&r, planes[i], DRM_MODE_OBJECT_PLANE, wanted[k].name, wanted[k].value);
	}
	if (r.lost)
		return -22;
	struct drm_mode_atomic all = { .flags = flags, .count_objs = r.object, .objs_ptr = (uintptr_t)r.objects, .count_props_ptr = (uintptr_t)r.counts, .props_ptr = (uintptr_t)r.properties, .prop_values_ptr = (uintptr_t)r.values };
	return drm(DRM_IOCTL_MODE_ATOMIC, &all);
}

static int stop(const char *what, int result)
{
	say("%s failed: %d", what, result);
	return 1;
}

static int start(void)
{
	static struct drm_mode_modeinfo modes[1024];
	static uint32_t crtcs[16], connectors[16], encoders[16], planes[64], usable[64];
	int result;

	int folder = os_open("/run", 0);
	card = os_open("/dev/dri/card0", 2);
	if (card < 0)
		return stop("opening the display", card);
	struct drm_set_client_cap all_planes = { DRM_CLIENT_CAP_UNIVERSAL_PLANES, 1 }, atomic = { DRM_CLIENT_CAP_ATOMIC, 1 };
	drm(DRM_IOCTL_SET_MASTER, NULL);
	if ((result = drm(DRM_IOCTL_SET_CLIENT_CAP, &all_planes)) < 0 || (result = drm(DRM_IOCTL_SET_CLIENT_CAP, &atomic)) < 0)
		return stop("asking for atomic commits", result);

	struct drm_mode_card_res found = { .crtc_id_ptr = (uintptr_t)crtcs, .count_crtcs = 16, .connector_id_ptr = (uintptr_t)connectors, .count_connectors = 16 };
	if ((result = drm(DRM_IOCTL_MODE_GETRESOURCES, &found)) < 0)
		return stop("listing the display's parts", result);

	uint32_t connector = 0, possible = 0;
	struct drm_mode_modeinfo mode = { 0 };
	for (uint32_t i = 0; i < found.count_connectors && i < 16 && !connector; i++) {
		struct drm_mode_get_connector ask = { .connector_id = connectors[i] };
		if (drm(DRM_IOCTL_MODE_GETCONNECTOR, &ask) < 0 || ask.connector_type != DRM_MODE_CONNECTOR_DSI || ask.connection != 1)
			continue;
		if (ask.count_modes > 1024)
			ask.count_modes = 1024;
		ask.modes_ptr = (uintptr_t)modes;
		ask.encoders_ptr = (uintptr_t)encoders;
		ask.count_encoders = ask.count_encoders < 16 ? ask.count_encoders : 16;
		ask.count_props = 0;
		if (drm(DRM_IOCTL_MODE_GETCONNECTOR, &ask) < 0 || !ask.count_encoders)
			continue;
		struct drm_mode_get_encoder encoder = { .encoder_id = ask.encoder_id ? ask.encoder_id : encoders[0] };
		if (drm(DRM_IOCTL_MODE_GETENCODER, &encoder) < 0)
			continue;
		for (uint32_t k = 0; k < ask.count_modes && !connector; k++)
			if (modes[k].hdisplay == WIDTH && modes[k].vdisplay == HEIGHT && modes[k].vrefresh == 90) {
				connector = ask.connector_id;
				possible = encoder.possible_crtcs;
				mode = modes[k];
			}
	}
	if (!connector || !possible)
		return stop("finding the 4128x2208 screen", -2);
	int at = 0;
	while (!(possible >> at & 1))
		at++;
	if (at >= (int)found.count_crtcs)
		return stop("finding its display pipe", -2);
	uint32_t crtc = crtcs[at];
	say("connector %d, pipe %d, mode %s", (int)connector, (int)crtc, mode.name);

	struct drm_mode_get_plane_res list = { .plane_id_ptr = (uintptr_t)planes, .count_planes = 64 };
	if ((result = drm(DRM_IOCTL_MODE_GETPLANERESOURCES, &list)) < 0)
		return stop("listing the planes", result);
	int count = 0;
	for (uint32_t i = 0; i < list.count_planes && i < 64; i++) {
		struct drm_mode_get_plane plane = { .plane_id = planes[i] };
		if (drm(DRM_IOCTL_MODE_GETPLANE, &plane) >= 0 && plane.possible_crtcs >> at & 1)
			usable[count++] = planes[i];
	}
	say("%d planes", count);

	struct drm_mode_create_dumb buffer = { .width = WIDTH, .height = HEIGHT, .bpp = 32 };
	if ((result = drm(DRM_IOCTL_MODE_CREATE_DUMB, &buffer)) < 0)
		return stop("making a picture buffer", result);
	struct drm_mode_map_dumb where = { .handle = buffer.handle };
	if ((result = drm(DRM_IOCTL_MODE_MAP_DUMB, &where)) < 0)
		return stop("reaching the picture buffer", result);
	unsigned char *shown = os_map(card, buffer.size, where.offset);
	canvas = os_map(-1, (size_t)ACROSS * DOWN * 4, 0);
	places[0] = os_map(-1, (size_t)EYE * HEIGHT * 4, 0);
	places[1] = os_map(-1, (size_t)EYE * HEIGHT * 4, 0);
	if (!shown || !canvas || !places[0] || !places[1])
		return stop("mapping the picture buffer", -12);
	char lines[2][48] = { "", "" };
	lens_start();
	prepare();
	turn_ring(0);
	text(lines);
	show(shown, buffer.pitch, 1);
	struct drm_mode_fb_cmd2 frame = { .width = WIDTH, .height = HEIGHT, .pixel_format = DRM_FORMAT_XRGB8888, .handles = { buffer.handle }, .pitches = { buffer.pitch } };
	if ((result = drm(DRM_IOCTL_MODE_ADDFB2, &frame)) < 0)
		return stop("registering the picture", result);
	struct drm_mode_create_blob blob = { .data = (uintptr_t)&mode, .length = sizeof mode };
	if ((result = drm(DRM_IOCTL_MODE_CREATEPROPBLOB, &blob)) < 0)
		return stop("registering the mode", result);

	for (int first = 0; first + STRIPS <= count; first++) {
		uint32_t *four = usable + first;
		result = commit(connector, crtc, blob.blob_id, frame.fb_id, four, DRM_MODE_ATOMIC_ALLOW_MODESET | DRM_MODE_ATOMIC_TEST_ONLY);
		say("planes %d %d %d %d: test %d", (int)four[0], (int)four[1], (int)four[2], (int)four[3], result);
		if (result < 0)
			continue;
		result = commit(connector, crtc, blob.blob_id, frame.fb_id, four, DRM_MODE_ATOMIC_ALLOW_MODESET);
		say("shown: %d", result);
		if (result < 0)
			continue;
		brightness();
		say("the picture is up");
		for (int step = 1; os_wait(); step++) {
			int news = message(folder, lines);
			if (news)
				text(lines);
			turn_ring(step);
			show(shown, buffer.pitch, news);
		}
		return 0;
	}
	return stop("showing the picture", result);
}
