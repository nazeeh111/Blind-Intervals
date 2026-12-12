"""Bundle only the self-contained paper inputs, then build from the archive."""
import argparse
import gzip
import hashlib
import io
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

SOURCES=("main.tex","theory.tex","experiment.tex","evidence.tex","findings.tex",
         "references.tex","envelopes.pdf","design.pdf")


def package(out):
    out.mkdir(parents=True,exist_ok=True)
    archive=out/"source.tar.gz"
    with io.BytesIO() as binary:
        with tarfile.open(mode="w",fileobj=binary,format=tarfile.USTAR_FORMAT) as f:
            for name in SOURCES:
                p=Path("paper")/name
                if p.is_symlink() or not p.is_file():
                    raise ValueError("missing or linked paper source: "+name)
                raw=p.read_bytes()
                entry=tarfile.TarInfo(name)
                entry.size=len(raw)
                f.addfile(entry,io.BytesIO(raw))
        with archive.open("wb") as dst:
            with gzip.GzipFile(filename="",fileobj=dst,mode="wb",mtime=0) as gz:
                gz.write(binary.getvalue())
    return archive


def compile_source(archive, target, engine, offline, resources):
    with tarfile.open(archive) as f:
        if tuple(f.getnames())!=SOURCES:
            raise ValueError("source archive membership changed")
        for name in SOURCES:
            member=f.getmember(name)
            if not member.isfile():
                raise ValueError("unexpected member")
            (target/name).write_bytes(f.extractfile(member).read())
    if engine=="auto":
        engine="pdflatex" if shutil.which("pdflatex") else "tectonic"
    if engine=="tectonic":
        opts=["--only-cached"] if offline else []
        if resources is not None:
            opts.extend(["--bundle",str(resources.resolve(strict=True))])
        cmd=["tectonic","--keep-logs",*opts,"main.tex"]
        runs=1
    else:
        cmd=["pdflatex","-interaction=nonstopmode","-halt-on-error","-no-shell-escape","main.tex"]
        runs=3
    for _ in range(runs):
        subprocess.run(cmd,check=True,cwd=target)
    log=(target/"main.log").read_text(errors="replace")
    for marker in ("Overfull", "undefined references", "undefined citations",
                   "Missing character:", "LaTeX Error:", "There were undefined",
                   "Rerun to get cross-references right", "multiply defined"):
        if marker in log:
            raise ValueError(marker+" in "+str(target/"main.log"))
    return target/"main.pdf"


def run(out,engine,offline,resources=None):
    scratch=Path("work/typeset")
    scratch.mkdir(exist_ok=True,parents=True)
    d=Path(tempfile.mkdtemp(prefix="bundle-",dir=scratch))
    # Build from a new archive. Leave any existing release intact on TeX failure.
    archive=package(d)
    compiled=compile_source(archive,d,engine,offline,resources)
    out.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(archive,out/archive.name)
    archive=out/archive.name
    outpdf=out/"pdf"/"methane-bounds.pdf"
    outpdf.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(compiled,outpdf)
    print("Clean build:",d)
    for file in (archive,outpdf):
        print(hashlib.sha256(file.read_bytes()).hexdigest(),file)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=Path("output"))
    parser.add_argument("--engine",choices=["auto","pdflatex","tectonic"],default="auto")
    parser.add_argument("--offline",action="store_true",help="Tectonic cached resources only")
    parser.add_argument("--resources",type=Path,help="optional local Tectonic bundle")
    args=parser.parse_args()
    run(args.out,args.engine,args.offline,args.resources)
