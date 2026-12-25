// voxvoice: VOX talks to this through its standard input and output only. No network, no files written (except by "make").
//   first line in:  <talker gguf>\t<codec gguf>\t<folder with voices>\t<MB of graphics memory that must be free>
//   first line out: ready <device> <MB still free>   |   no <reason>
//   then, for every sentence   in:  <voice> <language> <seed> <most frames> <temperature> <bytes>\n<text>
//                              out: int32 samples, then that many int16 (24 kHz mono). -1 means it failed
#include "qwen.h"
#include "ggml-backend.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <map>
#include <string>
#include <vector>
#ifdef _WIN32
#include <windows.h>
#include <fcntl.h>
#include <io.h>
static FILE * open_utf8(const std::string & p, const wchar_t * mode) { std::wstring w(p.size() + 1, 0); MultiByteToWideChar(CP_UTF8, 0, p.c_str(), -1, &w[0], (int) w.size()); return _wfopen(w.c_str(), mode); }
#define OPEN(p, m) open_utf8(p, L##m)
#else
#define OPEN(p, m) fopen((p).c_str(), m)
#endif

struct voice { std::vector<float> spk; std::vector<int32_t> codes; int T = 0; std::string text; };

static bool line(std::string & s) {
    s.clear(); int c;
    while ((c = getchar()) != EOF && c != '\n') if (c != '\r') s += (char) c;
    return c != EOF || !s.empty();
}
static std::vector<std::string> cut(const std::string & s, char by) {
    std::vector<std::string> out(1);
    for (char c : s) if (c == by) out.emplace_back(); else out.back() += c;
    return out;
}
static bool read_voice(const std::string & path, voice & v) {        // "VOXV", dims, T, books, text bytes, then the three parts
    FILE * f = OPEN(path, "rb"); if (!f) return false;
    char m[4]; int32_t h[4]; bool ok = fread(m, 1, 4, f) == 4 && !memcmp(m, "VOXV", 4) && fread(h, 4, 4, f) == 4 && h[0] > 0 && h[0] < 8192 && h[1] > 0 && h[1] < 1000 && h[2] == 16 && h[3] > 0 && h[3] < 4000;
    if (ok) { v.spk.resize(h[0]); v.codes.resize((size_t) h[1] * h[2]); v.text.resize(h[3]); v.T = h[1];
        ok = fread(v.spk.data(), 4, v.spk.size(), f) == v.spk.size() && fread(v.codes.data(), 4, v.codes.size(), f) == v.codes.size() && fread(&v.text[0], 1, v.text.size(), f) == v.text.size(); }
    fclose(f); return ok;
}
static struct qt_context * start(const char * talker, const char * codec, const char * device) {
    struct qt_init_params p; qt_init_default_params(&p); p.talker_path = talker; p.codec_path = codec; p.device = device; return qt_init(&p);
}
static int no(const char * why) { printf("no %s\n", why); fflush(stdout); return 3; }

int main(int argc, char ** argv) {
#ifdef _WIN32
    _setmode(_fileno(stdin), _O_BINARY); _setmode(_fileno(stdout), _O_BINARY);
#endif
    qt_log_set([](enum qt_log_level l, const char * m, void *) { static const bool all = getenv("VOXVOICE_LOG") != nullptr; if (all || l >= QT_LOG_ERROR) fprintf(stderr, "%s\n", m); }, nullptr);
    if (argc == 7 && !strcmp(argv[1], "make")) {                     // make <talker> <codec> <raw float32 24 kHz> <text> <out>
        FILE * f = fopen(argv[4], "rb"); std::vector<float> a; float x; while (f && fread(&x, 4, 1, f) == 1) a.push_back(x); if (f) fclose(f);
        struct qt_context * q = start(argv[2], argv[3], nullptr); struct qt_voice_ref r = {};
        if (!q || qt_extract_voice_ref(q, a.data(), (int) a.size(), &r) != QT_STATUS_OK) { fprintf(stderr, "%s\n", qt_last_error()); return 1; }
        int32_t h[4] = {r.ref_spk_dim, r.ref_T, r.num_codebooks, (int32_t) strlen(argv[5])}; FILE * o = fopen(argv[6], "wb");
        fwrite("VOXV", 1, 4, o); fwrite(h, 4, 4, o); fwrite(r.ref_spk_emb, 4, h[0], o); fwrite(r.ref_codes, 4, (size_t) h[1] * h[2], o); fwrite(argv[5], 1, h[3], o); fclose(o); return 0;
    }
    std::string s; if (!line(s)) return 1;
    auto w = cut(s, '\t'); if (w.size() < 4) return no("arguments");
    ggml_backend_load_all();
    std::string device; size_t need = (size_t) atoi(w[3].c_str()) << 20, most = 0; bool gpu = false;
    for (size_t i = 0; i < ggml_backend_dev_count(); i++) {          // the graphics card with the most free memory
        ggml_backend_dev_t d = ggml_backend_dev_get(i); if (ggml_backend_dev_type(d) != GGML_BACKEND_DEVICE_TYPE_GPU) continue;
        size_t free = 0, total = 0; ggml_backend_dev_memory(d, &free, &total); gpu = true;
        fprintf(stderr, "%s %s free %zu of %zu MB\n", ggml_backend_dev_name(d), ggml_backend_dev_description(d), free >> 20, total >> 20);
        if (free > most) { most = free; device = ggml_backend_dev_name(d); }
    }
    if (!gpu) return no("card");
    if (most < need) return no("memory");
    struct qt_context * q = start(w[0].c_str(), w[1].c_str(), device.c_str()); if (!q) return no("start");
    for (size_t i = 0; i < ggml_backend_dev_count(); i++)            // what is left for others, now that everything is loaded
        if (device == ggml_backend_dev_name(ggml_backend_dev_get(i))) { size_t total = 0; ggml_backend_dev_memory(ggml_backend_dev_get(i), &most, &total); }
    printf("ready %s %zu\n", device.c_str(), most >> 20); fflush(stdout);
    std::map<std::string, voice> all;
    while (line(s)) {
        auto a = cut(s, ' '); if (a.size() != 6) break;
        size_t n = (size_t) atol(a[5].c_str()); std::string text(n, 0); if (n > 8000 || fread(&text[0], 1, n, stdin) != n) break;
        voice & v = all[a[0]]; int32_t count = -1; struct qt_audio out = {}; std::vector<int16_t> pcm;
        if (v.T || (a[0].find_first_of("/\\.") == std::string::npos && read_voice(w[2] + "/" + a[0] + ".voice", v))) {
            struct qt_tts_params p; qt_tts_default_params(&p); p.text = text.c_str(); p.lang = a[1].c_str(); p.seed = atoll(a[2].c_str()); p.max_new_tokens = atoi(a[3].c_str());
            float t = (float) atof(a[4].c_str()); if (t > 0) { p.temperature = t; p.subtalker_temperature = t; }
            p.ref_text = v.text.c_str(); p.ref_spk_emb = v.spk.data(); p.ref_spk_dim = (int) v.spk.size(); p.ref_codes = v.codes.data(); p.ref_T = v.T;
            if (qt_synthesize(q, &p, &out) == QT_STATUS_OK && out.samples) {
                count = out.n_samples; pcm.resize(count);
                for (int i = 0; i < count; i++) pcm[i] = (int16_t) lrintf(fmaxf(-1, fminf(1, out.samples[i])) * 32767);
            } else fprintf(stderr, "%s\n", qt_last_error());
            qt_audio_free(&out);
        }
        fwrite(&count, 4, 1, stdout); if (count > 0) fwrite(pcm.data(), 2, pcm.size(), stdout); fflush(stdout);
    }
    qt_free(q); return 0;
}
