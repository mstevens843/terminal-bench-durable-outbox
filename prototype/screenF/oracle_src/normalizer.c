/* Legacy provider transcript normalizer.
 *
 * PRIVATE SOURCE. Shipped only as a stripped native binary.
 *
 * The input is a SEQUENCE of events, not a flat record. Behaviour depends on
 * event order, multiplicity, interleaving, and on string content (evidence ids,
 * chunk split points), so the input space is combinatorial rather than a small
 * enum grid. That is deliberate: an enum grid can be swept exhaustively by
 * differential testing, a sequence space cannot.
 */

#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ------------------------------------------------------------------ JSON */

typedef enum { JNULL, JBOOL, JNUM, JSTR, JARR, JOBJ } JT;

typedef struct J {
    JT t;
    int b;
    double n;
    char *s;
    struct J **kids;
    char **keys;
    int n_kids;
} J;

static const char *P;

static J *jnew(JT t) {
    J *j = calloc(1, sizeof(J));
    j->t = t;
    return j;
}
static void skipws(void) {
    while (*P && (*P == ' ' || *P == '\t' || *P == '\n' || *P == '\r')) P++;
}
static J *jparse(void);

static char *pstring(void) {
    if (*P != '"') return NULL;
    P++;
    size_t cap = 32, len = 0;
    char *out = malloc(cap);
    while (*P && *P != '"') {
        char c = *P++;
        if (c == '\\' && *P) {
            char e = *P++;
            switch (e) {
                case 'n': c = '\n'; break;
                case 't': c = '\t'; break;
                case 'r': c = '\r'; break;
                case 'b': c = '\b'; break;
                case 'f': c = '\f'; break;
                case 'u': {
                    /* keep it simple: emit the raw 4 hex digits' low byte */
                    char hex[5] = {0};
                    for (int i = 0; i < 4 && *P; i++) hex[i] = *P++;
                    c = (char)strtol(hex, NULL, 16);
                    break;
                }
                default: c = e;
            }
        }
        if (len + 2 > cap) { cap *= 2; out = realloc(out, cap); }
        out[len++] = c;
    }
    if (*P == '"') P++;
    out[len] = 0;
    return out;
}

static void push(J *j, char *key, J *val) {
    j->kids = realloc(j->kids, sizeof(J *) * (j->n_kids + 1));
    j->keys = realloc(j->keys, sizeof(char *) * (j->n_kids + 1));
    j->kids[j->n_kids] = val;
    j->keys[j->n_kids] = key;
    j->n_kids++;
}

static J *jparse(void) {
    skipws();
    if (!*P) return NULL;
    if (*P == '{') {
        P++;
        J *o = jnew(JOBJ);
        skipws();
        if (*P == '}') { P++; return o; }
        for (;;) {
            skipws();
            char *k = pstring();
            if (!k) return NULL;
            skipws();
            if (*P != ':') return NULL;
            P++;
            J *v = jparse();
            if (!v) return NULL;
            push(o, k, v);
            skipws();
            if (*P == ',') { P++; continue; }
            if (*P == '}') { P++; return o; }
            return NULL;
        }
    }
    if (*P == '[') {
        P++;
        J *a = jnew(JARR);
        skipws();
        if (*P == ']') { P++; return a; }
        for (;;) {
            J *v = jparse();
            if (!v) return NULL;
            push(a, NULL, v);
            skipws();
            if (*P == ',') { P++; continue; }
            if (*P == ']') { P++; return a; }
            return NULL;
        }
    }
    if (*P == '"') {
        J *s = jnew(JSTR);
        s->s = pstring();
        return s;
    }
    if (!strncmp(P, "true", 4)) { P += 4; J *j = jnew(JBOOL); j->b = 1; return j; }
    if (!strncmp(P, "false", 5)) { P += 5; J *j = jnew(JBOOL); j->b = 0; return j; }
    if (!strncmp(P, "null", 4)) { P += 4; return jnew(JNULL); }
    {
        char *end;
        double d = strtod(P, &end);
        if (end == P) return NULL;
        P = end;
        J *j = jnew(JNUM);
        j->n = d;
        return j;
    }
}

static J *jget(J *o, const char *k) {
    if (!o || o->t != JOBJ) return NULL;
    for (int i = 0; i < o->n_kids; i++)
        if (o->keys[i] && !strcmp(o->keys[i], k)) return o->kids[i];
    return NULL;
}
static const char *jstr(J *j) { return (j && j->t == JSTR) ? j->s : NULL; }

/* --------------------------------------------------------------- lattice */

enum { D_PASS = 0, D_FAIL = 1, D_ABSTAIN = 2, D_ERROR = 3, D_NONE = -1 };
static const char *DNAME[] = {"PASS", "FAIL", "ABSTAIN", "ERROR"};

static int joind(int a, int b) { return a > b ? a : b; }

static int verdict_of(const char *s) {
    if (!s) return D_NONE;
    if (!strcasecmp(s, "pass")) return D_PASS;
    if (!strcasecmp(s, "fail")) return D_FAIL;
    if (!strcasecmp(s, "hold")) return D_ABSTAIN;
    return D_NONE;
}

/* first whole word of pass/fail/hold */
static int prose_verdict(const char *t) {
    if (!t) return D_NONE;
    static const char *w[] = {"pass", "fail", "hold"};
    static const int d[] = {D_PASS, D_FAIL, D_ABSTAIN};
    size_t n = strlen(t);
    for (size_t i = 0; i < n; i++) {
        if (i && (isalnum((unsigned char)t[i - 1]) || t[i - 1] == '_')) continue;
        for (int k = 0; k < 3; k++) {
            size_t L = 4;
            if (i + L <= n && !strncasecmp(t + i, w[k], L)) {
                if (i + L == n || !(isalnum((unsigned char)t[i + L]) || t[i + L] == '_'))
                    return d[k];
            }
        }
    }
    return D_NONE;
}

/* --------------------------------------------------------------- streams */

#define MAXS 64
typedef struct {
    int sid, used, sealed, seal_seq, last_seq;
    char *buf;
    size_t len, cap;
} Stream;

static Stream S[MAXS];
static int n_streams;

static Stream *stream_for(int sid) {
    for (int i = 0; i < n_streams; i++)
        if (S[i].used && S[i].sid == sid) return &S[i];
    if (n_streams >= MAXS) return NULL;
    Stream *s = &S[n_streams++];
    s->sid = sid; s->used = 1; s->sealed = 0; s->seal_seq = -1; s->last_seq = -1;
    s->cap = 64; s->len = 0; s->buf = malloc(s->cap); s->buf[0] = 0;
    return s;
}
static void stream_add(Stream *s, const char *p) {
    size_t L = strlen(p);
    if (s->len + L + 1 > s->cap) {
        while (s->len + L + 1 > s->cap) s->cap *= 2;
        s->buf = realloc(s->buf, s->cap);
    }
    memcpy(s->buf + s->len, p, L);
    s->len += L;
    s->buf[s->len] = 0;
}

/* ------------------------------------------------------------- evidence */

#define MAXE 256
static char *EV[MAXE];
static int n_ev;

static void ev_add(const char *id) {
    for (int i = 0; i < n_ev; i++) if (!strcmp(EV[i], id)) return;
    if (n_ev < MAXE) EV[n_ev++] = strdup(id);
}
/* drop by PREFIX, so order of add/drop matters */
static void ev_drop(const char *prefix) {
    size_t L = strlen(prefix);
    int w = 0;
    for (int i = 0; i < n_ev; i++) {
        if (!strncmp(EV[i], prefix, L)) continue;
        EV[w++] = EV[i];
    }
    n_ev = w;
}
static int cmpstr(const void *a, const void *b) {
    return strcmp(*(char *const *)a, *(char *const *)b);
}

/* ---------------------------------------------------------------- panel */

#define MAXR 32
static char *ROLE[MAXR];
static int RV[MAXR];
static int n_roles;

/* last occurrence per role wins, across every panel event */
static void panel_set(const char *role, int v) {
    for (int i = 0; i < n_roles; i++)
        if (!strcmp(ROLE[i], role)) { RV[i] = v; return; }
    if (n_roles < MAXR) { ROLE[n_roles] = strdup(role); RV[n_roles] = v; n_roles++; }
}

/* ------------------------------------------------------------ normalize */

static void emit(int dec, const char *conf, const char *reason) {
    qsort(EV, n_ev, sizeof(char *), cmpstr);
    printf("{\"confidence\": \"%s\", \"decision\": \"%s\", \"evidence\": [",
           conf, DNAME[dec]);
    for (int i = 0; i < n_ev; i++) printf("%s\"%s\"", i ? ", " : "", EV[i]);
    printf("], \"reason_code\": \"%s\"}\n", reason);
}

static void fmtnum(double d, char *out) {
    double r = d;
    char tmp[64];
    snprintf(tmp, sizeof tmp, "%.4f", r);
    /* trim trailing zeros, then a trailing dot */
    char *p = tmp + strlen(tmp) - 1;
    while (p > tmp && *p == '0') *p-- = 0;
    if (p > tmp && *p == '.') { *p-- = 0; strcat(tmp, ".0"); }
    strcpy(out, tmp);
}

int main(int argc, char **argv) {
    static char in[1 << 20];
    size_t n = 0;
    FILE *f = stdin;
    if (argc > 1) { f = fopen(argv[1], "r"); if (!f) return 2; }
    n = fread(in, 1, sizeof(in) - 1, f);
    in[n] = 0;

    P = in;
    J *doc = jparse();
    if (!doc || doc->t != JOBJ) { emit(D_ERROR, "UNKNOWN", "bad_input"); return 0; }

    const char *prov = jstr(jget(doc, "provider"));
    const char *dkey = NULL;
    if (prov && !strcmp(prov, "alpha")) dkey = "verdict";
    else if (prov && !strcmp(prov, "beta")) dkey = "decision";
    else if (prov && !strcmp(prov, "gamma")) dkey = "call";
    if (!dkey) { emit(D_ERROR, "UNKNOWN", "unknown_provider"); return 0; }

    J *events = jget(doc, "events");
    int prose_dec = D_NONE, halt = 0; /* 0 ok 1 cut 2 blocked 3 refused */
    int any_seal = 0;

    if (events && events->t == JARR) {
        for (int i = 0; i < events->n_kids; i++) {
            J *e = events->kids[i];
            if (!e || e->t != JOBJ) continue;
            const char *k = jstr(jget(e, "k"));
            if (!k) continue;
            if (!strcmp(k, "mull")) continue;             /* never an answer */
            if (!strcmp(k, "say")) {
                int v = prose_verdict(jstr(jget(e, "text")));
                if (v != D_NONE) prose_dec = v;           /* last say wins */
            } else if (!strcmp(k, "frag")) {
                J *sj = jget(e, "sid");
                int sid = sj && sj->t == JNUM ? (int)sj->n : 0;
                Stream *s = stream_for(sid);
                if (!s) continue;
                /* a fragment arriving AFTER that stream was sealed is ignored */
                if (s->sealed) continue;
                const char *part = jstr(jget(e, "part"));
                if (part) stream_add(s, part);
                s->last_seq = i;
            } else if (!strcmp(k, "seal")) {
                J *sj = jget(e, "sid");
                int sid = sj && sj->t == JNUM ? (int)sj->n : 0;
                Stream *s = stream_for(sid);
                if (!s) continue;
                if (!s->sealed) { s->sealed = 1; s->seal_seq = i; any_seal = 1; }
            } else if (!strcmp(k, "panel")) {
                J *items = jget(e, "items");
                if (items && items->t == JARR)
                    for (int q = 0; q < items->n_kids; q++) {
                        J *it = items->kids[q];
                        const char *role = jstr(jget(it, "role"));
                        int v = verdict_of(jstr(jget(it, "v")));
                        if (role && v != D_NONE) panel_set(role, v);
                    }
            } else if (!strcmp(k, "evid")) {
                J *add = jget(e, "add");
                if (add && add->t == JARR)
                    for (int q = 0; q < add->n_kids; q++) {
                        const char *id = jstr(add->kids[q]);
                        if (id) ev_add(id);
                    }
                J *drop = jget(e, "drop");
                if (drop && drop->t == JARR)
                    for (int q = 0; q < drop->n_kids; q++) {
                        const char *pre = jstr(drop->kids[q]);
                        if (pre) ev_drop(pre);
                    }
            } else if (!strcmp(k, "halt")) {
                const char *how = jstr(jget(e, "how"));
                if (how && !strcmp(how, "cut")) halt = 1;
                else if (how && !strcmp(how, "blocked")) halt = 2;
                else if (how && !strcmp(how, "refused")) halt = 3;
            }
        }
    }

    /* Decision comes from the HIGHEST sid that is sealed and parses; if none is
     * sealed, from the LAST stream (by arrival) that parses. */
    int dec = D_NONE;
    int have_conf = 0, conf_unknown = 0;
    double conf_min = 0;
    int chose = -1;

    for (int pass = 0; pass < 2 && chose < 0; pass++) {
        int best = -1;
        for (int i = 0; i < n_streams; i++) {
            if (pass == 0 && !S[i].sealed) continue;
            if (pass == 1 && S[i].sealed) continue;
            const char *save = P;
            P = S[i].buf;
            J *o = jparse();
            P = save;
            if (!o || o->t != JOBJ) continue;
            if (best < 0) best = i;
            else if (pass == 0 ? (S[i].sid > S[best].sid) : (S[i].last_seq > S[best].last_seq))
                best = i;
        }
        if (best >= 0) chose = best;
    }

    /* confidence is the MINIMUM across every sealed stream that parses; if any
     * such stream lacks a usable confidence the result is UNKNOWN */
    for (int i = 0; i < n_streams; i++) {
        if (!S[i].sealed) continue;
        const char *save = P;
        P = S[i].buf;
        J *o = jparse();
        P = save;
        if (!o || o->t != JOBJ) continue;
        J *c = jget(o, "conf");
        if (!c || c->t != JNUM) { conf_unknown = 1; continue; }
        if (!have_conf || c->n < conf_min) { conf_min = c->n; have_conf = 1; }
    }

    J *payload = NULL;
    if (chose >= 0) {
        const char *save = P;
        P = S[chose].buf;
        payload = jparse();
        P = save;
        int v = verdict_of(jstr(jget(payload, dkey)));
        if (v != D_NONE) dec = v;
    }

    char conf[64];
    if (chose < 0 || conf_unknown || !have_conf) strcpy(conf, "UNKNOWN");
    else fmtnum(conf_min, conf);

    if (dec == D_NONE && prose_dec != D_NONE) { dec = prose_dec; strcpy(conf, "UNKNOWN"); }

    const char *reason = "ok";

    /* panel: severity floor over DEDUPLICATED roles. With exactly one distinct
     * role it is advisory and cannot move a decision that already exists. */
    if (n_roles > 0) {
        int floor = D_PASS;
        for (int i = 0; i < n_roles; i++) floor = joind(floor, RV[i]);
        if (dec == D_NONE) {
            dec = floor;
            if (floor != D_PASS) reason = "panel_floor";
        } else if (n_roles > 1) {
            dec = joind(dec, floor);
            if (floor != D_PASS) reason = "panel_floor";
        }
    }
    if (dec == D_NONE) dec = D_ERROR;

    if (halt == 2) {
        if (any_seal) reason = "blocked_after_seal";
        else { dec = D_ABSTAIN; strcpy(conf, "UNKNOWN"); reason = "safety_block"; n_ev = 0; }
    } else if (halt == 3) {
        dec = D_ABSTAIN; strcpy(conf, "UNKNOWN"); reason = "refusal"; n_ev = 0;
    } else if (halt == 1) {
        if (!any_seal) { dec = D_ERROR; strcpy(conf, "UNKNOWN"); reason = "truncated"; n_ev = 0; }
        else reason = "cut_after_seal";
    }

    /* evidence effects, only under the four clean reason codes, and only when a
     * structured payload exists */
    if (payload && (!strcmp(reason, "ok") || !strcmp(reason, "panel_floor") ||
                    !strcmp(reason, "blocked_after_seal") || !strcmp(reason, "cut_after_seal"))) {
        if (n_ev == 0) {
            dec = joind(dec, D_ERROR);
            reason = "evidence_missing";
        }
    }

    emit(dec, conf, reason);
    return 0;
}
