extern int main(void); extern void (*__s[])(void), (*__e[])(void);
void start(void) { for (void (**f)(void) = __s; f < __e; f++) (*f)(); main(); }
void *_sbrk(int n) { extern char end; static char *h; if (!h) h = &end; char *p = h; h += n; return p; }
