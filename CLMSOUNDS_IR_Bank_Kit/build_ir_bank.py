#!/usr/bin/env python3
"""Build a private, local, non-destructive CLMSOUNDS IR bank (Python 3.8+)."""
import argparse
import collections
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import sys
import tempfile
from datetime import datetime, timezone

SOURCE_DEFAULT = Path.home() / "Library/CloudStorage/Source/CLMSOUNDS/CLMSoundsproj/IRs"
OUTPUT_DEFAULT = Path.home() / "Library/Application Support/CLMSOUNDS/IRBank/v1.0"
AUDIO = {".wav", ".wave", ".aiff", ".aif", ".aifc", ".flac"}
MODELS = {".nam", ".onnx", ".pt", ".pth"}
MEASUREMENTS = {".sofa", ".mat", ".npy", ".npz"}
PROPRIETARY = {".aeir"}
ARCHIVES = {".zip", ".tar", ".gz", ".7z", ".rar"}
SKIP_DIRS = {".git", "__MACOSX", ".svn", ".hg"}
SKIP_FILES = {".DS_Store", "Thumbs.db"}
CATEGORIES = [
    "01_Amplificadores", "02_Gabinetes_Altofalantes", "03_Microfones",
    "04_Ambientes", "05_Revisao",
]
CAB_GROUPS = {
    "impulses - guitar speaker cabinets", "aempulses_v1", "guitar cab impulse files 1-30",
    "guitar cab impulse files 31 to 50", "guitar cab impulse files 51-60",
    "sperimental pack 1.0.9", "ultimatemetal guitar impulse files",
    "marshall 1960a impulses", "aes_24_192sfipack3", "fredman-impulses",
    "catharsis-awesometime-fredman", "peavey 4x10", "jensen 10 inch",
    "electrovoice 12", "electrovoice 4x12",
}
COMBO_GROUPS = {
    "fender princeton", "fender pro junior", "mesa nomad 55", "randall",
    "peavey delta blues 15", "mesa boogie studio 22 (12 inch)",
    "fender 81 super champ", "fender 59 bassman reissue",
    "fender 68 vibrolux reverb", "marshall g15r", "matchless chieftain 2x12",
    "marshall plexi", "marshall jcm2000", "fender bassman", "fender tweed champ 58",
}
BRANDS = (("Ampeg","ampeg"), ("Eden","eden"), ("SWR","swr"), ("Fender","fender"),
          ("Marshall","marshall|marshll"), ("Mesa Boogie","mesa(?: boogie)?"),
          ("Celestion","celestion"), ("Peavey","peavey"), ("Jensen","jensen"),
          ("Electro-Voice","electro[ -]?voice|evm12l"), ("Matchless","matchless"),
          ("Randall","randall"), ("Line 6","line[ -]?6"), ("Behringer","behringer"),
          ("Vox","vox"), ("Orange","orange"), ("Hartke","hartke"),
          ("Aguilar","aguilar"), ("AKG","akg"), ("Shure","shure"),
          ("Sennheiser","sennheiser"), ("Neumann","neumann"), ("Royer","royer"),
          ("Beyerdynamic","beyerdynamic"), ("Universal Audio","universal audio"),
          ("Neve","neve"), ("API","api"))

def is_doc(p):
    n = p.name.lower()
    return (p.suffix.lower() in {".txt",".md",".pdf",".rtf"} or
            any(x in n for x in ("licence","license","copying","readme","read me","read this")))

def classify(rel):
    p = Path(rel); parts = p.parts; low = str(p).lower()
    root = parts[0].lower() if parts else ""
    group = parts[1] if len(parts) > 2 else "Unsorted"
    g = group.lower(); ext = p.suffix.lower(); n = p.stem.lower()
    instrument = "nao_determinado"
    sub = ""
    if ext in MODELS:
        cat, sub, kind = "05_Revisao", "Modelos_neurais", "neural_model_candidate"
    elif ext in PROPRIETARY:
        if "altiverb" in g:
            cat, sub, kind = "04_Ambientes", "Altiverb_AEIR_formato_proprietario", "proprietary_room_ir_candidate"
        else:
            cat, sub, kind = "05_Revisao", "Formatos_proprietarios", "proprietary_ir_candidate"
    elif ext in MEASUREMENTS:
        cat, sub, kind = "05_Revisao", "Dados_de_medicao", "measurement_container_candidate"
    elif ext not in AUDIO:
        cat, kind = "", "archive" if ext in ARCHIVES else ("documentation" if is_doc(p) else "other")
    elif root == "mic.ir":
        if g in {"mair-library-and-renderer","asynchmulchiarray"}:
            cat, sub, kind = "03_Microfones", "Arrays_espaciais_nao_emulacao_individual", "spatial_rir_candidate"
        else:
            cat, sub, kind = "03_Microfones", "Individuais_a_verificar", "unverified_mic_candidate"
    elif root == "room.ir":
        if g == "noises" or re.search(r"(^|[_ /-])noise(s)?([_. /-]|$)", n):
            cat, sub, kind = "05_Revisao", "Ruido_referencia", "noise_reference_candidate"
        else:
            cat, sub, kind = "04_Ambientes", "RIR_WAV", "room_rir_candidate"
    elif root == "amp.ir":
        if g.startswith("bass -") or " bass" in n:
            instrument = "baixo"
        elif g in CAB_GROUPS or g.startswith("celestion") or g in COMBO_GROUPS:
            instrument = "guitarra_provavel"
        if g in {"pod", "line 6 vetta", "behringer ultra-g"}:
            cat, sub, kind = "05_Revisao", "Modeladores", "modeler_capture_candidate"
        elif g == "bass - ampeg svt" and "d-i-out" in n:
            cat, sub, kind = "01_Amplificadores", "Baixo_DI", "amp_direct_output_candidate"
        elif g.startswith("bass -"):
            cat, sub, kind = "02_Gabinetes_Altofalantes", "Baixo", "bass_cab_or_miked_chain_candidate"
        elif g in CAB_GROUPS or g.startswith("celestion"):
            cat, sub, kind = "02_Gabinetes_Altofalantes", "Guitarra", "guitar_cab_candidate"
        elif g in COMBO_GROUPS:
            cat, sub, kind = "02_Gabinetes_Altofalantes", "Combos_e_amplificadores_microfonados", "miked_amp_cab_chain_candidate"
        else:
            cat, sub, kind = "05_Revisao", "Amp_ou_gabinete_indeterminado", "unclassified_amp_cab_candidate"
    else:
        cat, sub, kind = "05_Revisao", "Outros", "unclassified_audio_candidate"
    hits = [name for name, pattern in BRANDS if re.search(r"(?<![a-z0-9])(?:"+pattern+r")(?![a-z0-9])",low)]
    return {"source_group": group, "category": cat, "subcategory": sub, "instrument": instrument, "asset_kind": kind,
            "brand_hints": hits, "equipment_hint": group if root == "amp.ir" else "",
            "classification_status": "path_inference_only", "license_status": "review_required",
            "commercial_distribution": "not_approved"}

def hash_file(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()

def wav_info(p):
    """Inspect RIFF/RIFX/RF64 headers; no waveform is modified."""
    with p.open("rb") as f:
        header = f.read(12)
        if len(header)!=12 or header[:4] not in (b"RIFF",b"RIFX",b"RF64") or header[8:]!=b"WAVE":
            raise ValueError("not a supported WAV container")
        endian = ">" if header[:4]==b"RIFX" else "<"
        fmt = None; data_len = None; rf64_data = None; total=p.stat().st_size
        while f.tell()+8 <= total:
            ch=f.read(8)
            tag,n=ch[:4],struct.unpack(endian+"I",ch[4:])[0]
            start=f.tell()
            if tag==b"ds64" and n>=28:
                b=f.read(28); rf64_data=struct.unpack("<QQQI",b)[1]
            elif tag==b"fmt ":
                b=f.read(min(n,64))
                if len(b)<16: raise ValueError("invalid fmt chunk")
                code,channels,rate,byte_rate,block,bits=struct.unpack(endian+"HHIIHH",b[:16])
                valid_bits=bits
                if code==0xfffe and len(b)>=40:
                    valid_bits=struct.unpack(endian+"H",b[18:20])[0] or bits
                    code=struct.unpack(endian+"H",b[24:26])[0]
                fmt=(code,channels,rate,block,bits,valid_bits)
            elif tag==b"data":
                if n==0xffffffff and rf64_data is not None: n=rf64_data
                if n > total-start: raise ValueError("truncated data chunk")
                data_len=n
            if n>total-start: raise ValueError("truncated chunk")
            if fmt and data_len is not None: break
            f.seek(start+n+(n%2))
        if not fmt or data_len is None: raise ValueError("missing fmt/data chunk")
        code,channels,rate,block,bits,valid_bits=fmt
        if min(channels,rate,block,bits)<=0: raise ValueError("invalid WAV parameters")
        if code not in (1,3): raise ValueError(f"unsupported WAV encoding {code}")
        if data_len%block: raise ValueError("partial audio frame")
        frames=data_len//block
        return {"sample_rate_hz":rate,"bit_depth":valid_bits,"container_bit_depth":bits,
                "channels":channels,"frames":frames,"duration_seconds":round(frames/rate,9),
                "encoding":"PCM integer" if code==1 else "IEEE float","metadata_status":"header_verified"}

def info(p):
    ext=p.suffix.lower()
    if ext in {".wav",".wave"}:
        try: return wav_info(p)
        except (OSError,ValueError,struct.error) as e: return {"metadata_status":"header_error","metadata_error":str(e)}
    if ext==".nam":
        try:
            with p.open(encoding="utf-8") as f: o=json.load(f)
            if not isinstance(o,dict): raise ValueError("not a JSON object")
            if "architecture" not in o or "weights" not in o: raise ValueError("missing architecture/weights")
            return {"metadata_status":"nam_structure_checked","nam_version":o.get("version"),
                    "nam_architecture":o.get("architecture"),"sample_rate_hz":o.get("sample_rate")}
        except (OSError,ValueError,UnicodeError) as e: return {"metadata_status":"nam_error","metadata_error":str(e)}
    return {"metadata_status":"format_not_parsed"}

def iter_files(root):
    for d,dirs,files in os.walk(root,followlinks=False):
        dirs[:]=sorted(x for x in dirs if x not in SKIP_DIRS and not x.startswith(".") and not (Path(d)/x).is_symlink())
        for n in sorted(files):
            p=Path(d)/n
            if n not in SKIP_FILES and not n.startswith(".") and not p.is_symlink() and p.is_file():
                yield p

def safe_component(s):
    s=re.sub(r"[\x00-\x1f/:\\]","_",s).strip(" .")
    return s[:100] or "Unsorted"

def write_csv(path,rows):
    keys=["source_path","bank_path","source_group","category","subcategory","instrument","asset_kind","brand_hints","equipment_hint","extension","size_bytes","sha256","duplicate_of","sample_rate_hz","bit_depth","container_bit_depth","channels","frames","duration_seconds","encoding","metadata_status","metadata_error","license_status","commercial_distribution","classification_status"]
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=keys,extrasaction="ignore");w.writeheader()
        for r in rows:
            row=dict(r); row["brand_hints"]="; ".join(r.get("brand_hints",[]));w.writerow(row)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,default=SOURCE_DEFAULT)
    parser.add_argument("--output",type=Path,default=OUTPUT_DEFAULT)
    parser.add_argument("--mode",choices=["link","copy","index"],default="link",
                        help="link: relative symbolic links (no audio duplication); copy: copies unique originals; index: metadata only")
    args=parser.parse_args()
    root=args.source.expanduser().resolve(); out=args.output.expanduser().resolve()
    if not root.is_dir(): parser.error(f"source folder not found: {root}")
    if out.exists(): parser.error(f"output already exists: {out}; choose a new --output (no overwrite)")
    if out==root or root in out.parents or out in root.parents: parser.error("source and output must be separate, non-nested folders")
    out.parent.mkdir(parents=True,exist_ok=True)
    temp=Path(tempfile.mkdtemp(prefix=".clmsounds-build-",dir=out.parent))
    rows=[]; inventory=[]; seen={}; errors=[]
    try:
        for cat in CATEGORIES: (temp/"Assets"/cat).mkdir(parents=True)
        (temp/"Metadata").mkdir()
        files=list(iter_files(root)); total=len(files)
        print(f"Found {total} files. Reading headers and SHA-256 (source unchanged).",flush=True)
        for i,p in enumerate(files,1):
            rel=p.relative_to(root).as_posix(); c=classify(rel)
            try: size=p.stat().st_size
            except OSError as e:
                errors.append({"source_path":rel,"error":str(e)});continue
            r={"source_path":rel,"extension":p.suffix.lower(),"size_bytes":size,**c}
            inventory.append(r.copy())
            if not c["category"]: continue
            r.update(info(p))
            try: digest=hash_file(p)
            except OSError as e:
                r.update(metadata_status="read_error",metadata_error=str(e));errors.append({"source_path":rel,"error":str(e)});rows.append(r);continue
            r["sha256"]=digest
            dedup_key=(digest,c["category"],c["subcategory"])
            if dedup_key in seen:
                r["duplicate_of"]=seen[dedup_key]["source_path"]
                r["bank_path"]=seen[dedup_key].get("bank_path")
            else:
                # Include hash suffix for case-insensitive filesystem collisions and identical filenames.
                group=safe_component(c["source_group"]); stem=safe_component(p.stem)
                target=Path("Assets")/c["category"]/c["subcategory"]/group/(stem+"__"+digest[:16]+p.suffix.lower())
                if args.mode!="index":
                    dest=temp/target;dest.parent.mkdir(parents=True,exist_ok=True)
                    if args.mode=="link": dest.symlink_to(os.path.relpath(p,dest.parent))
                    else: shutil.copy2(p,dest)
                    r["bank_path"]=target.as_posix()
                else: r["bank_path"]=None
                seen[dedup_key]=r
            rows.append(r)
            if i%200==0 or i==total: print(f"{i}/{total} scanned",flush=True)
        summary={"schema_version":"1.0","created_utc":datetime.now(timezone.utc).isoformat(),
                 "mode":args.mode,"source_root":str(root),"all_files":len(inventory),"asset_candidates":len(rows),
                 "unique_hashed_assets":len({k[0] for k in seen}),"duplicate_assets":sum("duplicate_of" in r for r in rows),
                 "extensions":dict(collections.Counter(r["extension"] for r in rows)),
                 "categories":dict(collections.Counter(r["category"] for r in rows)),
                 "metadata_status":dict(collections.Counter(r.get("metadata_status","not_checked") for r in rows)),
                 "commercial_approved":0,"read_errors":len(errors),
                 "notice":"Asset type and equipment are inferred from filenames; audio not listening-tested; licenses not approved."}
        meta=temp/"Metadata"
        (meta/"catalog.json").write_text(json.dumps({"summary":summary,"assets":rows},ensure_ascii=False,indent=2),encoding="utf-8")
        (meta/"inventory.json").write_text(json.dumps(inventory,ensure_ascii=False,indent=2),encoding="utf-8")
        (meta/"license_documents.json").write_text(json.dumps([r for r in inventory if r["asset_kind"]=="documentation"],ensure_ascii=False,indent=2),encoding="utf-8")
        (meta/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
        (meta/"errors.json").write_text(json.dumps(errors,ensure_ascii=False,indent=2),encoding="utf-8")
        write_csv(meta/"catalog.csv",rows)
        (temp/"README.txt").write_text("CLMSOUNDS IR Bank v1.0 — private local archive.\nAll licenses require review. Do not publish assets.\nLink mode requires the original source folder to remain in place.\nThe JSON catalog references source paths relative to source_root and bank paths relative to this bank.\n",encoding="utf-8")
        temp.rename(out)
        print(json.dumps(summary,ensure_ascii=False,indent=2))
        print("Bank created at:",out)
    except BaseException:
        shutil.rmtree(temp,ignore_errors=True)
        raise

if __name__=="__main__": main()
