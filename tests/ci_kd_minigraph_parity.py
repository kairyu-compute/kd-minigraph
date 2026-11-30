#!/usr/bin/env python3
"""Differential parity and reader edge-case test suite for kd-minigraph vs stock minigraph v0.21."""

from __future__ import annotations

import argparse
import gzip
import os
import random
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path


def make_bgzf(raw: bytes, block_size: int = 8192, trailing_empty_blocks: int = 1) -> bytes:
    """Create a valid BGZF byte stream using standard zlib raw deflate."""
    out = bytearray()
    for off in range(0, len(raw), block_size):
        chunk = raw[off : off + block_size]
        out.extend(_bgzf_block(chunk))
    for _ in range(trailing_empty_blocks):
        out.extend(_bgzf_block(b""))
    return bytes(out)


def _bgzf_block(chunk: bytes) -> bytes:
    comp = zlib.compressobj(6, zlib.DEFLATED, -zlib.MAX_WBITS)
    cdata = comp.compress(chunk) + comp.flush()
    bsize = 18 + len(cdata) + 8 - 1
    header = (
        bytes([0x1F, 0x8B, 0x08, 0x04, 0, 0, 0, 0, 0, 0xFF])
        + struct.pack("<H", 6)
        + b"BC"
        + struct.pack("<HH", 2, bsize)
    )
    crc = zlib.crc32(chunk) & 0xFFFFFFFF
    trailer = struct.pack("<II", crc, len(chunk) & 0xFFFFFFFF)
    return header + cdata + trailer


def make_multimember_gzip(raw: bytes, parts: int = 3) -> bytes:
    step = max(1, len(raw) // parts)
    out = bytearray()
    for i in range(0, len(raw), step):
        out.extend(gzip.compress(raw[i : i + step]))
    return bytes(out)


def mutate_seq(seq: str, rng: random.Random, snp_rate: float = 0.005, add_sv: bool = True) -> str:
    bases = "ACGT"
    chars = list(seq)
    for i in range(len(chars)):
        if rng.random() < snp_rate:
            alts = [b for b in bases if b != chars[i]]
            chars[i] = rng.choice(alts)
    out = "".join(chars)
    if add_sv and len(out) > 25000:
        ins1 = "".join(rng.choice(bases) for _ in range(600))
        ins2 = "".join(rng.choice(bases) for _ in range(350))
        # Delete 500 bp around 8 kb and insert 600 bp around 15 kb and 350 bp around 22 kb
        out = out[:8000] + out[8500:15000] + ins1 + out[15000:22000] + ins2 + out[22000:]
    return out


def generate_synthetic_fixtures(tmp: Path) -> dict[str, Path]:
    rng = random.Random(20260401)
    bases = "ACGT"
    ref_contigs = {}
    for idx in range(3):
        ref_contigs[f"chr{idx + 1}"] = "".join(rng.choice(bases) for _ in range(45000))

    ref_fa = tmp / "syn_ref.fa"
    strain1_fa = tmp / "syn_strain1.fa"
    strain2_fa = tmp / "syn_strain2.fa"
    reads_fq = tmp / "syn_reads.fq"

    with ref_fa.open("w", encoding="utf-8") as fh:
        for name, seq in ref_contigs.items():
            fh.write(f">{name}\n{seq}\n")

    with strain1_fa.open("w", encoding="utf-8") as fh:
        for name, seq in ref_contigs.items():
            m = mutate_seq(seq, rng, snp_rate=0.004, add_sv=True)
            fh.write(f"s1_{name}\n" if False else f">s1_{name}\n{m}\n")

    with strain2_fa.open("w", encoding="utf-8") as fh:
        for name, seq in ref_contigs.items():
            m = mutate_seq(seq, rng, snp_rate=0.008, add_sv=True)
            fh.write(f">s2_{name}\n{m}\n")

    with reads_fq.open("w", encoding="utf-8") as fh:
        rid = 0
        for name, seq in ref_contigs.items():
            for start in range(500, len(seq) - 4500, 1500):
                frag = mutate_seq(seq[start : start + 4000], rng, snp_rate=0.02, add_sv=False)
                qual = "I" * len(frag)
                fh.write(f"@read_{rid}_{name}\n{frag}\n+\n{qual}\n")
                rid += 1

    ref_bytes = ref_fa.read_bytes()
    s1_bytes = strain1_fa.read_bytes()
    reads_bytes = reads_fq.read_bytes()

    ref_gz = tmp / "syn_ref.fa.gz"
    ref_gz.write_bytes(gzip.compress(ref_bytes))

    s1_mmgz = tmp / "syn_strain1.mm.fa.gz"
    s1_mmgz.write_bytes(make_multimember_gzip(s1_bytes, parts=4))

    reads_bgzf = tmp / "syn_reads.bgzf.fq.gz"
    reads_bgzf.write_bytes(make_bgzf(reads_bytes, block_size=8192, trailing_empty_blocks=2))

    empty_bgzf = tmp / "empty.bgzf.fq.gz"
    empty_bgzf.write_bytes(make_bgzf(b"", block_size=8192, trailing_empty_blocks=1))

    return {
        "ref_fa": ref_fa,
        "ref_gz": ref_gz,
        "strain1_fa": strain1_fa,
        "strain1_mmgz": s1_mmgz,
        "strain2_fa": strain2_fa,
        "reads_fq": reads_fq,
        "reads_bgzf": reads_bgzf,
        "empty_bgzf": empty_bgzf,
    }


def run_cmd(cmd: list[str], stdin_bytes: bytes | None = None, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        cmd,
        input=stdin_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        check=False,
    )
    return proc


def check_parity(
    name: str,
    stock_bin: Path,
    kd_bin: Path,
    stock_args: list[str],
    kd_args: list[str] | None = None,
    stdin_bytes: bytes | None = None,
    kd_env_extra: dict[str, str] | None = None,
    expect_nonempty: bool = True,
) -> bytes:
    if kd_args is None:
        kd_args = stock_args
    env_kd = os.environ.copy()
    if kd_env_extra:
        env_kd.update(kd_env_extra)

    p_stock = run_cmd([str(stock_bin), *stock_args], stdin_bytes=stdin_bytes)
    p_kd = run_cmd([str(kd_bin), *kd_args], stdin_bytes=stdin_bytes, env=env_kd)

    if p_stock.returncode != 0:
        raise AssertionError(
            f"[{name}] stock exited {p_stock.returncode}: {p_stock.stderr.decode('utf-8', 'replace')}"
        )
    if p_kd.returncode != 0:
        raise AssertionError(
            f"[{name}] kd-minigraph exited {p_kd.returncode}: {p_kd.stderr.decode('utf-8', 'replace')}"
        )

    if expect_nonempty and len(p_stock.stdout) == 0:
        raise AssertionError(f"[{name}] stock produced empty output unexpectedly")

    if p_stock.stdout != p_kd.stdout:
        s_lines = p_stock.stdout.decode("utf-8", "replace").splitlines()
        k_lines = p_kd.stdout.decode("utf-8", "replace").splitlines()
        diffs = 0
        first_diff = ""
        for idx in range(max(len(s_lines), len(k_lines))):
            sl = s_lines[idx] if idx < len(s_lines) else "<EOF>"
            kl = k_lines[idx] if idx < len(k_lines) else "<EOF>"
            if sl != kl:
                diffs += 1
                if not first_diff:
                    first_diff = f"line {idx + 1}:\n  stock: {sl[:200]}\n  kd   : {kl[:200]}"
        raise AssertionError(f"[{name}] MISMATCH: {diffs} line diffs ({len(s_lines)} vs {len(k_lines)} lines)\n{first_diff}")

    n_lines = p_kd.stdout.count(b"\n")
    print(f"PASS  {name:46s}  ({n_lines} lines, 0 diffs)")
    return p_kd.stdout


def main() -> int:
    parser = argparse.ArgumentParser(description="Differential parity suite for kd-minigraph vs stock minigraph v0.21")
    parser.add_argument("--stock", type=Path, required=True)
    parser.add_argument("--kd-minigraph", type=Path, required=True)
    parser.add_argument("--repo-test-dir", type=Path, default=Path(__file__).resolve().parents[1] / "test")
    parser.add_argument("--annot-dir", type=Path, default=None, help="Optional Canidae annotation_data directory")
    args = parser.parse_args()
    args.stock = args.stock.resolve()
    args.kd_minigraph = args.kd_minigraph.resolve()

    checks = 0

    # 1. Version & doctor & CLI budget validation checks
    p_ver = run_cmd([str(args.kd_minigraph), "--version"])
    assert p_ver.returncode == 0 and b"kd-minigraph 0.1.0rc1" in p_ver.stdout, f"Unexpected --version: {p_ver.stdout!r}"
    print(f"PASS  {'version_string':46s}  ({p_ver.stdout.decode().strip()})")
    checks += 1

    p_doc = run_cmd([str(args.kd_minigraph), "--doctor"])
    assert p_doc.returncode == 0 and b"codename: GreyhoundPG" in p_doc.stdout, f"Unexpected --doctor: {p_doc.stdout!r}"
    print(f"PASS  {'doctor_diagnostics':46s}  (rc=0)")
    checks += 1

    p_bad = run_cmd([str(args.kd_minigraph), "--memory-budget", "not-a-size", "a.fa"])
    assert p_bad.returncode == 1 and b"invalid --memory-budget" in p_bad.stderr, f"Invalid budget not rejected: {p_bad.returncode}"
    print(f"PASS  {'invalid_memory_budget_rejected':46s}  (rc=1)")
    checks += 1

    with tempfile.TemporaryDirectory(prefix="kd_mg_parity_") as td:
        tmp = Path(td)

        # 2. Upstream MT test fixtures
        if args.repo_test_dir.is_dir():
            mt_h = args.repo_test_dir / "MT-human.fa"
            mt_c = args.repo_test_dir / "MT-chimp.fa"
            mt_o = args.repo_test_dir / "MT-orangA.fa"
            mt_g = args.repo_test_dir / "MT.gfa"

            check_parity("mt_cxggs_3species", args.stock, args.kd_minigraph, ["-cxggs", "-l", "1000", "-d", "1000", "-t", "4", str(mt_h), str(mt_c), str(mt_o)])
            checks += 1
            check_parity("mt_asm_c_gaf", args.stock, args.kd_minigraph, ["-x", "asm", "-c", "-t", "4", str(mt_g), str(mt_o)])
            checks += 1
            check_parity("mt_lr_c_gaf", args.stock, args.kd_minigraph, ["-x", "lr", "-c", "-t", "4", str(mt_g), str(mt_c)])
            checks += 1
            check_parity("mt_call_bed", args.stock, args.kd_minigraph, ["--call", "-x", "asm", "-l", "1000", "-t", "4", str(mt_g), str(mt_o)])
            checks += 1
            check_parity("mt_cov_gfa", args.stock, args.kd_minigraph, ["--cov", "-x", "asm", "-l", "1000", "-t", "4", str(mt_g), str(mt_o)])
            checks += 1

        # 3. Synthetic multi-contig pangenome + compression/BGZF/budget edge cases
        fx = generate_synthetic_fixtures(tmp)
        syn_gfa = tmp / "syn_pan.gfa"
        gfa_bytes = check_parity(
            "syn_cxggs_plain_3strains",
            args.stock,
            args.kd_minigraph,
            ["-cxggs", "-l", "5000", "-d", "2000", "-t", "4", str(fx["ref_fa"]), str(fx["strain1_fa"]), str(fx["strain2_fa"])],
        )
        checks += 1
        syn_gfa.write_bytes(gfa_bytes)

        syn_gfa_bgzf = tmp / "syn_pan.bgzf.gfa.gz"
        syn_gfa_bgzf.write_bytes(make_bgzf(gfa_bytes, block_size=8192, trailing_empty_blocks=2))

        check_parity(
            "syn_cxggs_gz_and_multimember_gz",
            args.stock,
            args.kd_minigraph,
            ["-cxggs", "-l", "5000", "-d", "2000", "-t", "4", str(fx["ref_gz"]), str(fx["strain1_mmgz"]), str(fx["strain2_fa"])],
        )
        checks += 1

        check_parity(
            "syn_lr_c_bgzf_gfa_and_bgzf_fq",
            args.stock,
            args.kd_minigraph,
            ["-x", "lr", "-c", "-t", "4", str(syn_gfa_bgzf), str(fx["reads_bgzf"])],
        )
        checks += 1

        check_parity(
            "syn_lr_c_force_zlib_bgzf",
            args.stock,
            args.kd_minigraph,
            ["-x", "lr", "-c", "-t", "4", str(syn_gfa_bgzf), str(fx["reads_bgzf"])],
            kd_env_extra={"KD_MINIGRAPH_FORCE_ZLIB": "1"},
        )
        checks += 1

        check_parity(
            "syn_lr_c_stdin_bgzf",
            args.stock,
            args.kd_minigraph,
            ["-x", "lr", "-c", "-t", "4", str(syn_gfa), "-"],
            stdin_bytes=fx["reads_bgzf"].read_bytes(),
        )
        checks += 1

        check_parity(
            "syn_lr_c_empty_bgzf",
            args.stock,
            args.kd_minigraph,
            ["-x", "lr", "-c", "-t", "4", str(syn_gfa), str(fx["empty_bgzf"])],
            expect_nonempty=False,
        )
        checks += 1

        check_parity(
            "syn_lr_c_memory_budget_256M",
            args.stock,
            args.kd_minigraph,
            ["-x", "lr", "-c", "-t", "4", str(syn_gfa), str(fx["reads_fq"])],
            kd_args=["--memory-budget", "256M", "-x", "lr", "-c", "-t", "4", str(syn_gfa), str(fx["reads_fq"])],
        )
        checks += 1

        check_parity(
            "syn_asm_c_memory_budget_128M_auto_threads",
            args.stock,
            args.kd_minigraph,
            ["-x", "asm", "-c", "-t", "1", str(syn_gfa), str(fx["strain2_fa"])],
            kd_args=["--memory-budget", "128M", "-x", "asm", "-c", str(syn_gfa), str(fx["strain2_fa"])],
        )
        checks += 1

        # Verify budget stderr diagnostic respects user -K override
        p_ovr = run_cmd([str(args.kd_minigraph), "--memory-budget", "256M", "-K", "10M", "-t", "2", "-x", "lr", str(syn_gfa), str(fx["reads_fq"])])
        assert p_ovr.returncode == 0
        err_txt = p_ovr.stderr.decode("utf-8", "replace")
        assert "[M::kd_minigraph_budget]" in err_txt and "-t 2 (user)" in err_txt and "-K 10000000 (user)" in err_txt, f"Unexpected budget log: {err_txt}"
        print(f"PASS  {'memory_budget_user_override_log':46s}  (verified)")
        checks += 1

        # 4. Canidae annot_ref.fa + annot_strain_target.fa fixtures (when supplied)
        if args.annot_dir is not None:
            annot_ref = args.annot_dir / "annot_ref.fa"
            annot_target = args.annot_dir / "annot_strain_target.fa"
            assert annot_ref.is_file() and annot_target.is_file(), f"Missing annot fixtures in {args.annot_dir}"

            annot_gfa = tmp / "annot_pan.gfa"
            annot_gfa_bytes = check_parity(
                "canidae_annot_cxggs",
                args.stock,
                args.kd_minigraph,
                ["-cxggs", "-t", "4", str(annot_ref), str(annot_target)],
            )
            checks += 1
            annot_gfa.write_bytes(annot_gfa_bytes)

            annot_gfa_bgzf = tmp / "annot_pan.bgzf.gfa.gz"
            annot_gfa_bgzf.write_bytes(make_bgzf(annot_gfa_bytes, block_size=32768, trailing_empty_blocks=1))

            check_parity(
                "canidae_annot_asm_c",
                args.stock,
                args.kd_minigraph,
                ["-x", "asm", "-c", "-t", "4", str(annot_gfa), str(annot_target)],
            )
            checks += 1

            check_parity(
                "canidae_annot_lr_c_bgzf_graph",
                args.stock,
                args.kd_minigraph,
                ["-x", "lr", "-c", "-t", "4", str(annot_gfa_bgzf), str(annot_target)],
            )
            checks += 1

            check_parity(
                "canidae_annot_asm_c_budget_256M",
                args.stock,
                args.kd_minigraph,
                ["-x", "asm", "-c", "-t", "4", str(annot_gfa), str(annot_target)],
                kd_args=["--memory-budget", "256M", "-x", "asm", "-c", "-t", "4", str(annot_gfa), str(annot_target)],
            )
            checks += 1

    print(f"\nAll {checks} / {checks} kd-minigraph differential parity checks PASSED with 0 diffs.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
