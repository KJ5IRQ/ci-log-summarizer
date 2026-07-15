"""Terminal-safe normalization for untrusted CI text and external labels."""

from __future__ import annotations


def normalize_text(value: str) -> str:
    """Remove ECMA-48 controls from a physical line or user-visible label.

    Complete CSI and string-control sequences are removed as units; an
    incomplete CSI or string control consumes the remaining text. Other C0/C1
    controls, including stray ESC bytes, are discarded. Tabs are retained.
    """

    normalized: list[str] = []
    index = 0
    length = len(value)
    while index < length:
        character = value[index]
        codepoint = ord(character)

        # ESC [ and C1 CSI: remove through the final byte, or fail closed at
        # the end of an incomplete sequence.
        if character == "\x1b" and index + 1 < length and value[index + 1] == "[":
            index += 2
            while index < length and not ("@" <= value[index] <= "~"):
                index += 1
            if index >= length:
                break
            index += 1
            continue
        if character == "\x9b":
            index += 1
            while index < length and not ("@" <= value[index] <= "~"):
                index += 1
            if index >= length:
                break
            index += 1
            continue

        # ESC ] and C1 OSC, plus other ECMA-48 string controls. Their payload
        # ends at BEL or ST (ESC \\ / C1 ST); an unterminated payload is not
        # allowed to leak into output.
        string_control = (
            (character == "\x1b" and index + 1 < length and value[index + 1] in "]P^_")
            or character in "\x90\x9d\x9e\x9f"
        )
        if string_control:
            index += 2 if character == "\x1b" else 1
            while index < length:
                if value[index] in "\x07\x9c":
                    index += 1
                    break
                if value[index] == "\x1b" and index + 1 < length and value[index + 1] == "\\":
                    index += 2
                    break
                index += 1
            else:
                break
            continue

        # Consume a conventional two-byte escape sequence. For malformed
        # escapes, dropping ESC alone still guarantees no control survives.
        if character == "\x1b":
            if index + 1 < length and "0" <= value[index + 1] <= "~":
                index += 2
            else:
                index += 1
            continue
        if codepoint < 0x20 and character != "\t" or 0x7F <= codepoint <= 0x9F:
            index += 1
            continue
        normalized.append(character)
        index += 1
    return "".join(normalized)


def safe_label(value: str, fallback: str) -> str:
    """Normalize a displayed label and ensure it remains nonempty."""

    return normalize_text(value) or fallback


def safe_error_detail(error: BaseException) -> str:
    """Render an exception without echoing an unsafe pathname from ``str``."""

    detail = error.strerror if isinstance(error, OSError) and error.strerror else str(error)
    return normalize_text(detail)
