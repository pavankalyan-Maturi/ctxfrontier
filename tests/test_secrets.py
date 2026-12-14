"""Guards: the key is read only from BENCH_ANTHROPIC_KEY and never written anywhere."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_backend_reads_only_bench_key():
    src = (ROOT / "ctxfrontier" / "backends" / "anthropic_backend.py").read_text()
    assert 'os.environ.get("BENCH_ANTHROPIC_KEY")' in src
    assert "ANTHROPIC_API_KEY" not in src


def test_no_key_material_in_repo():
    pat = re.compile(r"sk-ant-[A-Za-z0-9_\-]{10,}")
    for p in ROOT.rglob("*"):
        if p.is_file() and ".git" not in p.parts and p.suffix in {".py", ".toml", ".md", ".yml", ".yaml", ".txt", ".example"}:
            assert not pat.search(p.read_text(errors="ignore")), p


def test_workflows_never_echo_the_secret():
    for wf in (ROOT / ".github" / "workflows").glob("*.yml"):
        txt = wf.read_text()
        for line in txt.splitlines():
            code = line.split("#", 1)[0]
            if "BENCH_ANTHROPIC_KEY" in code and ("echo" in code or "print" in code or "cat " in code):
                raise AssertionError(f"{wf.name}: {line}")


def test_secret_only_reaches_steps_that_need_it():
    wf = (ROOT / ".github" / "workflows" / "benchmark.yml").read_text()
    assert wf.count("secrets.BENCH_ANTHROPIC_KEY") == 1          # only the run step
    assert "secrets." not in (ROOT / ".github" / "workflows" / "tests.yml").read_text()
