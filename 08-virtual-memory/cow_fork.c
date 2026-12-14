/*
 * cow_fork.c - same virtual address, different physical memory.
 *
 * Chapter 8, Section 8.7.1. This is the textbook's experiment. Each process
 * has its own virtual address space, so the global variable x has the same
 * virtual address in the parent and in the child, yet they are different
 * bytes of physical memory. After fork() the two processes share the page
 * read-only; when the child writes x, a page fault makes the kernel copy that
 * one page and give the child its own writable copy. That is copy-on-write,
 * and it is why starting a new process is cheap even for a big program.
 *
 * Linux/Unix only (uses fork). On Windows, run it under WSL.
 */
#include <stdio.h>
#include <unistd.h>
#include <sys/wait.h>

int x = 1;          /* a global: one virtual address, visible in both */

int main(void)
{
    printf("before fork: &x = %p, x = %d\n\n", (void *)&x, x);

    if (fork() == 0) {                 /* child process */
        x = 2;                         /* triggers copy-on-write */
        printf("child : &x = %p, x = %d\n", (void *)&x, x);
        return 0;
    }

    wait(NULL);                        /* parent waits for the child */
    printf("parent: &x = %p, x = %d\n", (void *)&x, x);

    printf("\nSame address in both, but different values: the parent still\n");
    printf("sees x = 1. Copy-on-write gave the child its own physical page\n");
    printf("the moment it wrote to x.\n");
    return 0;
}
