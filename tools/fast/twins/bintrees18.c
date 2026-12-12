/* tests/exec/bintrees18.sov: the same trees, allocation scheme, and checks. */
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

struct node { struct node *left, *right; };

static struct node *make(struct node **next, int depth) {
    struct node *p = (*next)++;
    p->left = depth ? make(next, depth - 1) : NULL;
    p->right = depth ? make(next, depth - 1) : NULL;
    return p;
}

static int64_t count(const struct node *p) {
    return p->left ? 1 + count(p->left) + count(p->right) : 1;
}

int main(void) {
    struct node *scratch = malloc(1048575 * sizeof *scratch);
    struct node *retained = malloc(524287 * sizeof *retained);
    if (!scratch || !retained) return 2;
    struct node *next = scratch;
    printf("%" PRId64 "\n", count(make(&next, 19)));
    next = retained;
    struct node *stay = make(&next, 18);
    for (int depth = 4; depth <= 18; depth += 2) {
        int64_t sum = 0;
        for (int i = 0; i < (1 << (22 - depth)); ++i) {
            next = scratch;
            sum += count(make(&next, depth));
        }
        printf("%" PRId64 "\n", sum);
    }
    printf("%" PRId64 "\n", count(stay));
    free(retained);
    free(scratch);
    return 0;
}
