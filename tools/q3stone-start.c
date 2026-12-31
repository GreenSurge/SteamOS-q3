extern int main(int, char **, char **);
extern void __libc_init(void *, void (*)(void), int (*)(int, char **, char **), void *);
extern void (*__preinit_array_start[])(void), (*__init_array_start[])(void), (*__fini_array_start[])(void);
__attribute__((used)) static void go(void *raw) { register long x0 __asm__("x0") = 0, x1 __asm__("x1") = 1031, x2 __asm__("x2") = 8192, x8 __asm__("x8") = 25; __asm__ volatile("svc 0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x8) : "memory");   /* the pipe on stdin holds 43 ms instead of 341 */
 void *s[] = { 0, __init_array_start, __fini_array_start, 0, 0, 0, 0 }; __libc_init(raw, 0, main, s); }
__asm__(".globl _start\n_start: mov x29,#0\n mov x30,#0\n mov x0,sp\n b go\n");
