"""Zip the whole PDF output folder so it can be downloaded in one go."""

import os
import zipfile


def zip_folder(folder: str, zip_path: str) -> str:
    """Zip every file under `folder` (keeping sub-folders) into zip_path. Returns zip_path."""
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for current, _, files in os.walk(folder):
            for name in files:
                full = os.path.join(current, name)
                archive.write(full, os.path.relpath(full, folder))
    return zip_path
