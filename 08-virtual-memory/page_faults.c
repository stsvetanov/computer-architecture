/*
 * page_faults.c - memory you allocate does not exist until you touch it.
 *
 * Chapter 8, Sections 8.3 and 8.7.3. malloc() reserves virtual address space,
 * but the kernel does not give you physical page frames until you actually
 * read or write each page. The first touch of each page causes a minor page
 * fault, which maps a frame; later touches are free. We allocate a big array
 * and count minor faults (via getrusage) on the FIRST pass and on the SECOND
 * pass. The first pass faults once per page; the second pass faults almost
 * never, because the pages are now present.
 *
 * Linux only (uses getrusage with ru_minflt). Run under WSL on Windows.
 */
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/resource.h>
#include "timer.h"

static long minor_faults(void)
{
    struct rusage ru;
    getrusage(RUSAGE_SELF, &ru);
    return ru.ru_minflt;
}

int main(void)
{
    long page = sysconf(_SC_PAGESIZE);
    size_t mb = 256;
    size_t bytes = mb * 1024 * 1024;
    size_t npages = bytes / page;

    printf("Page size: %ld bytes. Allocating %zu MB (%zu pages).\n\n",
           page, mb, npages);

    char *a = malloc(bytes);
    if (!a) { perror("malloc"); return 1; }

    /* First touch: write one byte in every page. */
    long f0 = minor_faults();
    double t0 = now_sec();
    for (size_t i = 0; i < bytes; i += page)
        a[i] = 1;
    double t1 = now_sec();
    long f1 = minor_faults();

    /* Second touch: the pages are already present. */
    double t2 = now_sec();
    for (size_t i = 0; i < bytes; i += page)
        a[i]++;
    double t3 = now_sec();
    long f2 = minor_faults();

    printf("First pass  (first touch): %6.1f ms, %ld minor page faults\n",
           (t1 - t0) * 1e3, f1 - f0);
    printf("Second pass (present)    : %6.1f ms, %ld minor page faults\n",
           (t3 - t2) * 1e3, f2 - f1);
    printf("\n");
    printf("The first pass faults roughly once per page (%zu pages) and is\n",
           npages);
    printf("much slower; the second pass touches the same memory with almost\n");
    printf("no faults. 'Allocating' memory is lazy - you pay on first use.\n");

    free(a);
    return 0;
}
