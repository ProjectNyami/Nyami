import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import __version__
from .settings import DEFAULT_SETTINGS

MAX_FILE_SIZE = 10 * 1024 * 1024
DEFAULT_BASE_URL = "https://www.nyami.cc"


class NyamiError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.message = message
        self.status = status


class NyamiClient:
    def __init__(self, api_key, base_url=None, timeout=120):
        if not api_key:
            raise NyamiError(
                "No API key. Set NYAMI_API_KEY, pass --api-key, or save a key from the TUI. "
                "Create a key at https://www.nyami.cc/dashboard/api-keys on an API plan."
            )
        self.api_key = api_key
        self.base_url = (base_url or os.environ.get("NYAMI_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        parsed = urllib.parse.urlsplit(self.base_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise NyamiError(
                f'Invalid base URL "{self.base_url}". It must start with http:// or https://.'
            )
        self.timeout = timeout

    def _headers(self, extra=None):
        headers = {
            "X-API-Key": self.api_key,
            "User-Agent": f"nyami-cli/{__version__}",
            "Accept": "application/json",
        }
        if extra:
            headers.update(extra)
        return headers

    def _request_json(self, method, path, data=None, headers=None):
        url = f"{self.base_url}{path}"
        request = urllib.request.Request(
            url, data=data, headers=self._headers(headers), method=method
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = response.read()
        except urllib.error.HTTPError as error:
            detail = ""
            try:
                raw_error = error.read().decode("utf-8", errors="replace")
                parsed = json.loads(raw_error)
                if isinstance(parsed, dict) and isinstance(parsed.get("error"), str):
                    detail = parsed["error"]
            except (ValueError, UnicodeDecodeError):
                detail = ""
            finally:
                error.close()
            message = detail or f"HTTP {error.code} from {url}"
            if error.code == 402:
                message = (
                    f"{message} Buy credits at https://www.nyami.cc/pricing or redeem a code at "
                    "https://www.nyami.cc/dashboard/redeem."
                )
            raise NyamiError(message, status=error.code) from error
        except urllib.error.URLError as error:
            raise NyamiError(
                f"Could not reach {url}: {error.reason}. Check your connection and --base-url."
            ) from error
        try:
            parsed = json.loads(body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as error:
            raise NyamiError(f"Invalid JSON response from {url}.") from error
        if not isinstance(parsed, dict):
            raise NyamiError(f"Unexpected response shape from {url}.")
        return parsed

    def submit(self, file_path, settings):
        path = Path(file_path)
        if not path.exists():
            raise NyamiError(f"File not found: {file_path}")
        if not path.is_file():
            raise NyamiError(f"Not a file: {file_path}")
        if path.suffix != ".py":
            raise NyamiError(f'Only .py files are supported, got "{path.name}".')
        data = path.read_bytes()
        if len(data) == 0:
            raise NyamiError(f"File is empty: {file_path}")
        if len(data) > MAX_FILE_SIZE:
            raise NyamiError(
                f"File is {len(data)} bytes; the API maximum is {MAX_FILE_SIZE} bytes (10 MB)."
            )

        boundary = f"----nyami{secrets.token_hex(16)}"
        filename = path.name.replace('"', "_")
        settings_json = json.dumps(settings, separators=(",", ":"))
        body = bytearray()
        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'.encode("utf-8")
        )
        body.extend(b"Content-Type: application/x-python\r\n\r\n")
        body.extend(data)
        body.extend(b"\r\n")
        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(b'Content-Disposition: form-data; name="settings"\r\n\r\n')
        body.extend(settings_json.encode("utf-8"))
        body.extend(f"\r\n--{boundary}--\r\n".encode("utf-8"))

        result = self._request_json(
            "POST",
            "/api/obfuscate",
            data=bytes(body),
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        job_id = result.get("jobId")
        if not isinstance(job_id, str) or not job_id:
            raise NyamiError("The API accepted the upload but returned no jobId.")
        return job_id

    def get_job(self, job_id):
        if not job_id or not isinstance(job_id, str):
            raise NyamiError("A job ID is required.")
        return self._request_json("GET", f"/api/obfuscate/{urllib.parse.quote(job_id, safe='')}")

    def download(self, download_url, destination, on_progress=None, should_cancel=None):
        destination_path = Path(destination)
        destination_path.parent.mkdir(parents=True, exist_ok=True)
        request = urllib.request.Request(download_url, headers=self._headers())
        temporary = destination_path.with_name(destination_path.name + ".part")
        if should_cancel and should_cancel():
            raise NyamiError("Build cancelled.")
        try:
            with urllib.request.urlopen(request, timeout=max(self.timeout, 300)) as response:
                content_length = response.headers.get("Content-Length")
                try:
                    total = int(content_length) if content_length else 0
                except ValueError:
                    total = 0
                downloaded = 0
                with open(temporary, "wb") as handle:
                    while True:
                        if should_cancel and should_cancel():
                            raise NyamiError("Build cancelled.")
                        chunk = response.read(64 * 1024)
                        if not chunk:
                            break
                        handle.write(chunk)
                        downloaded += len(chunk)
                        if on_progress:
                            on_progress(downloaded, total)
            os.replace(temporary, destination_path)
        except urllib.error.HTTPError as error:
            try:
                temporary.unlink()
            except OSError:
                pass
            detail = ""
            try:
                raw_error = error.read().decode("utf-8", errors="replace")
                parsed = json.loads(raw_error)
                if isinstance(parsed, dict) and isinstance(parsed.get("error"), str):
                    detail = parsed["error"]
            except (ValueError, UnicodeDecodeError):
                detail = ""
            finally:
                error.close()
            raise NyamiError(
                detail or f"Download failed with HTTP {error.code}.", status=error.code
            ) from error
        except urllib.error.URLError as error:
            try:
                temporary.unlink()
            except OSError:
                pass
            raise NyamiError(f"Download failed: {error.reason}.") from error
        except Exception:
            try:
                temporary.unlink()
            except OSError:
                pass
            raise
        return destination_path.stat().st_size

    def protect(
        self,
        file_path,
        settings=None,
        output_path=None,
        poll_interval=5.0,
        timeout=900.0,
        on_status=None,
        on_download=None,
        should_cancel=None,
    ):
        if should_cancel and should_cancel():
            raise NyamiError("Build cancelled.")
        job_id = self.submit(file_path, settings if settings is not None else DEFAULT_SETTINGS)
        if should_cancel and should_cancel():
            raise NyamiError("Build cancelled.")
        if on_status:
            on_status("submitted", {"jobId": job_id})
        deadline = time.monotonic() + timeout
        last_status = None
        job = None
        while True:
            if should_cancel and should_cancel():
                raise NyamiError("Build cancelled.")
            job = self.get_job(job_id)
            if should_cancel and should_cancel():
                raise NyamiError("Build cancelled.")
            status = job.get("status")
            if status != last_status:
                if on_status:
                    on_status(status or "UNKNOWN", job)
                last_status = status
            if status == "COMPLETED":
                break
            if status == "FAILED":
                detail = job.get("errorMessage") or "the build failed without an error message"
                raise NyamiError(f"Job {job_id} failed: {detail}")
            if time.monotonic() >= deadline:
                raise NyamiError(
                    f"Timed out after {timeout:.0f}s waiting for job {job_id}. "
                    f"Check it later with: nyami status {job_id}"
                )
            time.sleep(min(poll_interval, max(0.0, deadline - time.monotonic())))

        download_url = job.get("downloadUrl")
        if not isinstance(download_url, str) or not download_url:
            raise NyamiError(f"Job {job_id} completed but returned no downloadUrl.")
        source = Path(file_path)
        destination = (
            Path(output_path)
            if output_path
            else source.with_name(f"{source.stem}.protected{source.suffix}")
        )
        if on_status:
            on_status("DOWNLOADING", job)
        size = self.download(
            download_url, destination, on_progress=on_download, should_cancel=should_cancel
        )
        return {
            "jobId": job_id,
            "status": "COMPLETED",
            "inputFileName": job.get("inputFileName", source.name),
            "inputFileSize": job.get("inputFileSize"),
            "outputPath": str(destination),
            "outputFileSize": size,
            "completedAt": job.get("completedAt"),
        }
