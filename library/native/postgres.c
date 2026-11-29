/* Scalar status adapters preserve the actual void libpq ABI. */
#include <libpq-fe.h>
#include <stdint.h>

int32_t sov_pq_clear(PGresult *result) {
    if (!result) return -1;
    PQclear(result);
    return 0;
}

int32_t sov_pq_finish(PGconn *connection) {
    if (!connection) return -1;
    PQfinish(connection);
    return 0;
}
