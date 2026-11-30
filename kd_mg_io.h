#ifndef KD_MG_IO_H
#define KD_MG_IO_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

struct kd_mg_gz_s;
typedef struct kd_mg_gz_s kd_mg_gz_t;

/* Configure reader threads for parallel BGZF decompression and memory budget cap (0 = default). */
void kd_mg_io_set_config(int n_threads, uint64_t mem_budget_bytes);

/* Return 1 if compiled with libdeflate support, 0 otherwise. */
int kd_mg_io_has_libdeflate(void);

/* Return 1 if KD_MINIGRAPH_FORCE_ZLIB is active at runtime, 0 otherwise. */
int kd_mg_io_force_zlib(void);

/* Open a GFA/FASTA/FASTQ file or "-" for stdin (plain, gzip, or BGZF). */
kd_mg_gz_t *kd_mg_io_open(const char *fn);

/*
 * Read up to len uncompressed bytes into buf.
 * Fills len bytes unless EOF or an unrecoverable error occurs, returning 0 on EOF.
 */
int kd_mg_io_read(kd_mg_gz_t *fp, void *buf, int len);

void kd_mg_io_close(kd_mg_gz_t *fp);

#ifdef __cplusplus
}
#endif

#endif /* KD_MG_IO_H */
