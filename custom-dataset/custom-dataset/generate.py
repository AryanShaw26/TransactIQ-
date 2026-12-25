from __future__ import annotations
import argparse
import json
from pathlib import Path
from src.pipeline import generate, load_config

BASE=Path(__file__).resolve().parent
def main() -> None:
    parser=argparse.ArgumentParser(description="Generate synthetic TransactIQ research datasets")
    parser.add_argument("--config",default="config/dev.yaml",help="YAML configuration relative to this directory")
    parser.add_argument("--output",default=".",help="Output project directory")
    args=parser.parse_args(); config=load_config((BASE/args.config).resolve()); result=generate(config,Path(args.output).resolve())
    print(json.dumps({"rows":result["row_counts"],"fraud":result["fraud"],"runtime_seconds":result["runtime_seconds"]},indent=2))
if __name__=="__main__": main()
