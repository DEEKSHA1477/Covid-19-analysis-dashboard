"""
collect.py
----------
STEP 1: Download the Our World in Data (OWID) COVID-19 dataset.

Run:  python src/collect.py
      python src/collect.py --force   (re-download even if the file exists)

The file is ~90 MB, so we stream it to disk in chunks instead of
loading everything into memory at once.
"""
import sys
import requests

from config import RAW_CSV, RAW_DIR, DATA_URLS


def download_file(url: str, destination) -> None:
    """Stream a file from `url` to `destination`, printing progress."""
    print(f"Downloading from: {url}")
    with requests.get(url, stream=True, timeout=60) as response:
        response.raise_for_status()  # raise an error for 4xx/5xx responses
        # Note: we don't trust "content-length" for a progress total, because
        # the server sends gzip-compressed data and requests un-compresses it,
        # so the real file ends up much bigger than the header says.
        downloaded = 0

        # Write to a temporary file first, so a failed download never
        # leaves a half-written CSV behind.
        tmp_path = destination.with_suffix(".part")
        with open(tmp_path, "wb") as f:
            for chunk in response.iter_content(chunk_size=1024 * 1024):  # 1 MB
                f.write(chunk)
                downloaded += len(chunk)
                print(f"\r  {downloaded / 1e6:6.1f} MB downloaded", end="")
        print()
        tmp_path.replace(destination)


def main(force: bool = False) -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    if RAW_CSV.exists() and not force:
        print(f"File already exists: {RAW_CSV} ({RAW_CSV.stat().st_size / 1e6:.1f} MB)")
        print("Use --force to download it again.")
        return

    # Try each mirror in turn
    for url in DATA_URLS:
        try:
            download_file(url, RAW_CSV)
            print(f"Saved to: {RAW_CSV}")
            return
        except Exception as error:  # network error, 404, timeout ...
            print(f"  Failed: {error}")

    # Every mirror failed: tell the user how to do it manually
    print("\nCould not download the dataset automatically.")
    print("Please download it manually from:")
    for url in DATA_URLS:
        print(f"  {url}")
    print(f"and save it as:\n  {RAW_CSV}")
    sys.exit(1)


if __name__ == "__main__":
    main(force="--force" in sys.argv)
