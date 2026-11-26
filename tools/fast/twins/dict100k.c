/* Independent C hash table for the decimal-key insert/lookup audit. */
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { CAP = 1 << 18, N = 100000 };
struct entry { char key[6]; int value; };

static void decimal(char key[6], int n) {
    char reverse[5];
    int len = 0;
    do { reverse[len++] = '0' + n % 10; n /= 10; } while (n);
    for (int i = 0; i < len; ++i) key[i] = reverse[len - i - 1];
    key[len] = 0;
}

static struct entry *slot(struct entry *table, const char *key) {
    uint32_t h = 2166136261u;
    for (const char *p = key; *p; ++p) h = (h ^ (unsigned char)*p) * 16777619u;
    unsigned i = h & (CAP - 1);
    while (table[i].value && strcmp(table[i].key, key)) i = (i + 1) & (CAP - 1);
    return table + i;
}

int main(void) {
    struct entry *table = calloc(CAP, sizeof *table);
    if (!table) return 2;
    char key[6];
    int count = 0;
    for (int i = 0; i < N; ++i) {
        decimal(key, i);
        struct entry *e = slot(table, key);
        count += !e->value;
        strcpy(e->key, key);
        e->value = i + 1;
    }
    int64_t sum = 0;
    for (int i = N; i-- > 0;) {
        decimal(key, i);
        sum += slot(table, key)->value;
    }
    printf("%d\n%" PRId64 "\n", count, sum);
    free(table);
    return 0;
}
