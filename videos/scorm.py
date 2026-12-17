import os
import posixpath
import stat
import xml.etree.ElementTree as ET
import zipfile
from urllib.parse import urlparse


class ScormSecurityError(ValueError):
    """Raised when an uploaded SCORM archive fails security or manifest validation."""


class ScormSecurityService:
    MAX_ZIP_BYTES = 50 * 1024 * 1024
    MAX_UNCOMPRESSED_BYTES = 120 * 1024 * 1024
    MAX_FILES = 1500
    BLOCKED_EXTENSIONS = {
        '.py', '.pyc', '.pyo', '.php', '.phtml', '.sh', '.bash', '.zsh', '.rb', '.pl',
        '.cgi', '.exe', '.bat', '.cmd', '.ps1', '.dll', '.so', '.dylib', '.jsp', '.asp', '.aspx',
    }

    @classmethod
    def validate_h5p_url(cls, url: str) -> str:
        clean = (url or '').strip()
        if not clean:
            return ''
        parsed = urlparse(clean)
        if parsed.scheme not in ('https', 'http') or not parsed.netloc:
            raise ScormSecurityError("H5P activity embed URL must be a valid http(s) URL.")
        return clean

    @classmethod
    def sanitize_relative_path(cls, raw_path: str) -> str:
        normalized = (raw_path or '').replace('\\', '/').strip()
        if not normalized or normalized.startswith('/') or ':' in normalized.split('/')[0]:
            raise ScormSecurityError(f"Unsafe archive entry path: '{raw_path}'")
        clean = posixpath.normpath(normalized)
        if clean in ('.', '..') or clean.startswith('../') or clean.startswith('/'):
            raise ScormSecurityError(f"Path traversal detected in archive entry: '{raw_path}'")
        _, ext = os.path.splitext(clean.lower())
        if ext in cls.BLOCKED_EXTENSIONS:
            raise ScormSecurityError(f"Executable or server-script file '{clean}' is not permitted inside SCORM packages.")
        return clean

    @classmethod
    def _parse_manifest_bytes(cls, xml_bytes: bytes) -> dict:
        upper_head = xml_bytes[:4096].upper()
        if b'<!DOCTYPE' in upper_head or b'<!ENTITY' in upper_head:
            raise ScormSecurityError("Unsafe XML DOCTYPE or ENTITY declarations in imsmanifest.xml.")
        try:
            root = ET.fromstring(xml_bytes)
        except ET.ParseError as exc:
            raise ScormSecurityError(f"Invalid imsmanifest.xml: {exc}")

        version = '1.2'
        launch_file = ''
        title = ''

        for elem in root.iter():
            tag_lower = elem.tag.split('}')[-1].lower()
            text_val = (elem.text or '').strip()
            if tag_lower == 'schemaversion' and text_val:
                version = text_val
            elif tag_lower == 'title' and text_val and not title:
                title = text_val
            elif tag_lower == 'resource' and not launch_file:
                href = (elem.attrib.get('href') or '').strip()
                if href:
                    launch_file = href.split('?')[0].split('#')[0]

        if launch_file:
            launch_file = cls.sanitize_relative_path(launch_file)
        return {
            'version': version,
            'title': title,
            'launch_file': launch_file,
        }

    @classmethod
    def validate_and_extract_zip(cls, file_obj, target_dir: str) -> dict:
        file_size = getattr(file_obj, 'size', None)
        if file_size is not None and file_size > cls.MAX_ZIP_BYTES:
            raise ScormSecurityError("SCORM ZIP exceeds maximum 50 MB size limit.")

        if hasattr(file_obj, 'seek'):
            file_obj.seek(0)

        try:
            with zipfile.ZipFile(file_obj, 'r') as zf:
                infos = zf.infolist()
                if len(infos) > cls.MAX_FILES:
                    raise ScormSecurityError("SCORM archive exceeds maximum file count limit.")

                total_uncompressed = sum(max(0, info.file_size) for info in infos)
                if total_uncompressed > cls.MAX_UNCOMPRESSED_BYTES:
                    raise ScormSecurityError("SCORM archive exceeds maximum uncompressed size limit.")

                manifest_info = None
                safe_entries = []
                for info in infos:
                    if info.is_dir():
                        continue
                    mode = (info.external_attr >> 16)
                    if mode and stat.S_ISLNK(mode):
                        raise ScormSecurityError(f"Symbolic links are forbidden inside SCORM archives: '{info.filename}'")
                    clean_rel = cls.sanitize_relative_path(info.filename)
                    safe_entries.append((info, clean_rel))
                    if clean_rel.lower() == 'imsmanifest.xml':
                        manifest_info = info

                if not manifest_info:
                    raise ScormSecurityError("Valid SCORM package must contain imsmanifest.xml at the archive root.")

                manifest_meta = cls._parse_manifest_bytes(zf.read(manifest_info))
                launch_file = manifest_meta.get('launch_file') or ''
                rel_names_lower = {rel.lower(): rel for _, rel in safe_entries}
                if not launch_file or launch_file.lower() not in rel_names_lower:
                    # Fallback safely to root index.html if present
                    if 'index.html' in rel_names_lower:
                        launch_file = rel_names_lower['index.html']
                    elif not launch_file:
                        raise ScormSecurityError("imsmanifest.xml does not specify a valid launch resource href.")

                os.makedirs(target_dir, exist_ok=True)
                real_root = os.path.realpath(target_dir)
                for info, clean_rel in safe_entries:
                    dest_path = os.path.realpath(os.path.join(real_root, clean_rel))
                    if not (dest_path == real_root or dest_path.startswith(real_root + os.sep)):
                        raise ScormSecurityError(f"Extraction boundary check failed for '{clean_rel}'.")
                    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
                    with zf.open(info, 'r') as src, open(dest_path, 'wb') as out:
                        out.write(src.read())

                manifest_meta['launch_file'] = launch_file
                manifest_meta['file_count'] = len(safe_entries)
                return manifest_meta
        except zipfile.BadZipFile:
            raise ScormSecurityError("Uploaded file is not a valid ZIP archive.")
