"""Locate installed CUDA 12/cuDNN 9 DLLs for this process only."""
import os
from pathlib import Path
import sys

_DLL_HANDLES = []


def configure_cuda_dlls():
    if os.name != "nt":
        return []
    if _DLL_HANDLES:
        return []
    candidates = []
    for key, value in os.environ.items():
        if key == "CUDA_PATH" or key.startswith("CUDA_PATH_V12"):
            directory = Path(value) / "bin"
            if (directory / "cublas64_12.dll").is_file():
                candidates.append(directory)
    program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    candidates.extend(sorted((program_files / "NVIDIA GPU Computing Toolkit/CUDA").glob("v12.*/bin"),
                             reverse=True))
    candidates.extend(sorted((program_files / "NVIDIA/CUDNN").glob("v9*/bin/12*/x64"),
                             reverse=True))
    site_packages = Path(sys.prefix) / "Lib/site-packages/nvidia"
    for component in ("cublas", "cudnn", "cuda_runtime", "cuda_nvrtc"):
        candidates.extend((site_packages / component / "bin", site_packages / component / "lib"))
    paths = []
    for candidate in candidates:
        if candidate.is_dir() and str(candidate) not in paths:
            paths.append(str(candidate.resolve()))
            _DLL_HANDLES.append(os.add_dll_directory(str(candidate)))
    if paths:
        os.environ["PATH"] = os.pathsep.join(paths) + os.pathsep + os.environ.get("PATH", "")
        print("[CUDA] Process DLL search: " + "; ".join(paths))
    return paths

