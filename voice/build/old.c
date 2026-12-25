/* lets the Linux build run on systems from 2022 on: these few functions are newer than that in the C library, so they come along */
#include <stddef.h>
#include <sys/random.h>
#undef strtol
long strtol(const char *, char **, int); long long strtoll(const char *, char **, int); unsigned long strtoul(const char *, char **, int); unsigned long long strtoull(const char *, char **, int);
long __isoc23_strtol(const char * s, char ** e, int b) { return strtol(s, e, b); }
long long __isoc23_strtoll(const char * s, char ** e, int b) { return strtoll(s, e, b); }
unsigned long __isoc23_strtoul(const char * s, char ** e, int b) { return strtoul(s, e, b); }
unsigned long long __isoc23_strtoull(const char * s, char ** e, int b) { return strtoull(s, e, b); }
unsigned int arc4random(void) { unsigned int x = 0; if (getrandom(&x, sizeof x, 0) != sizeof x) x = 0x5bd1e995u; return x; }
float sqrtf(float x) { __asm__("sqrtss %1, %0" : "=x"(x) : "x"(x)); return x; }
