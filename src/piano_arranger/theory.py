"""Music theory primitives: key signatures, enharmonic spelling, chords, voice leading, and hand-span math."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

NOTE_NAME_TO_PC: Dict[str, int] = {
    "C": 0,
    "B#": 0,
    "C#": 1,
    "Db": 1,
    "D": 2,
    "D#": 3,
    "Eb": 3,
    "E": 4,
    "Fb": 4,
    "F": 5,
    "E#": 5,
    "F#": 6,
    "Gb": 6,
    "G": 7,
    "G#": 8,
    "Ab": 8,
    "A": 9,
    "A#": 10,
    "Bb": 10,
    "B": 11,
    "Cb": 11,
}

SHARP_NAMES: Tuple[str, ...] = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
FLAT_NAMES: Tuple[str, ...] = ("C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B")

# Circle-of-fifths key signature map: (tonic_pc, mode) -> fifths (-7..+7)
KEY_FIFTHS: Dict[Tuple[int, str], int] = {
    (0, "major"): 0,
    (7, "major"): 1,
    (2, "major"): 2,
    (9, "major"): 3,
    (4, "major"): 4,
    (11, "major"): 5,
    (6, "major"): 6,
    (1, "major"): -5,
    (8, "major"): -4,
    (3, "major"): -3,
    (10, "major"): -2,
    (5, "major"): -1,
    (9, "minor"): 0,
    (4, "minor"): 1,
    (11, "minor"): 2,
    (6, "minor"): 3,
    (1, "minor"): 4,
    (8, "minor"): 5,
    (3, "minor"): -6,
    (10, "minor"): -5,
    (5, "minor"): -4,
    (0, "minor"): -3,
    (7, "minor"): -2,
    (2, "minor"): -1,
}

# Exact named keys that prefer sharp vs flat fifths (e.g., F# major vs Gb major)
NAMED_KEY_FIFTHS: Dict[str, int] = {
    "C major": 0,
    "G major": 1,
    "D major": 2,
    "A major": 3,
    "E major": 4,
    "B major": 5,
    "F# major": 6,
    "C# major": 7,
    "F major": -1,
    "Bb major": -2,
    "Eb major": -3,
    "Ab major": -4,
    "Db major": -5,
    "Gb major": -6,
    "Cb major": -7,
    "A minor": 0,
    "E minor": 1,
    "B minor": 2,
    "F# minor": 3,
    "C# minor": 4,
    "G# minor": 5,
    "D# minor": 6,
    "D minor": -1,
    "G minor": -2,
    "C minor": -3,
    "F minor": -4,
    "Bb minor": -5,
    "Eb minor": -6,
    "Ab minor": -7,
}

FIFTHS_TO_MAJOR_KEY: Dict[int, str] = {
    -7: "Cb major",
    -6: "Gb major",
    -5: "Db major",
    -4: "Ab major",
    -3: "Eb major",
    -2: "Bb major",
    -1: "F major",
    0: "C major",
    1: "G major",
    2: "D major",
    3: "A major",
    4: "E major",
    5: "B major",
    6: "F# major",
    7: "C# major",
}

FIFTHS_TO_MINOR_KEY: Dict[int, str] = {
    -7: "Ab minor",
    -6: "Eb minor",
    -5: "Bb minor",
    -4: "F minor",
    -3: "C minor",
    -2: "G minor",
    -1: "D minor",
    0: "A minor",
    1: "E minor",
    2: "B minor",
    3: "F# minor",
    4: "C# minor",
    5: "G# minor",
    6: "D# minor",
    7: "A# minor",
}

MAJOR_SCALE_INTERVALS = (0, 2, 4, 5, 7, 9, 11)
NATURAL_MINOR_INTERVALS = (0, 2, 3, 5, 7, 8, 10)
HARMONIC_MINOR_INTERVALS = (0, 2, 3, 5, 7, 8, 11)

# Krumhansl-Schmuckler key-finding profiles (1990)
KS_MAJOR_PROFILE = (6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88)
KS_MINOR_PROFILE = (6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17)


@dataclass(frozen=True)
class KeyInfo:
    name: str
    tonic_name: str
    tonic_pc: int
    mode: str  # "major" or "minor"
    fifths: int

    @property
    def prefers_flats(self) -> bool:
        return self.fifths < 0

    @property
    def scale_pcs(self) -> Tuple[int, ...]:
        intervals = MAJOR_SCALE_INTERVALS if self.mode == "major" else NATURAL_MINOR_INTERVALS
        return tuple((self.tonic_pc + iv) % 12 for iv in intervals)

    @property
    def leading_tone_pc(self) -> int:
        return (self.tonic_pc + 11) % 12


@dataclass(frozen=True)
class ParsedChord:
    symbol: str
    root_name: str
    root_pc: int
    quality: str
    intervals: Tuple[int, ...]
    bass_pc: int
    bass_name: str

    @property
    def pitch_classes(self) -> Tuple[int, ...]:
        pcs = [(self.root_pc + iv) % 12 for iv in self.intervals]
        if self.bass_pc not in pcs:
            pcs.insert(0, self.bass_pc)
        return tuple(dict.fromkeys(pcs))


CHORD_QUALITY_INTERVALS: Dict[str, Tuple[int, ...]] = {
    "": (0, 4, 7),
    "maj": (0, 4, 7),
    "M": (0, 4, 7),
    "m": (0, 3, 7),
    "min": (0, 3, 7),
    "-": (0, 3, 7),
    "dim": (0, 3, 6),
    "o": (0, 3, 6),
    "dim7": (0, 3, 6, 9),
    "o7": (0, 3, 6, 9),
    "m7b5": (0, 3, 6, 10),
    "ø7": (0, 3, 6, 10),
    "aug": (0, 4, 8),
    "+": (0, 4, 8),
    "sus2": (0, 2, 7),
    "sus4": (0, 5, 7),
    "sus": (0, 5, 7),
    "5": (0, 7),
    "6": (0, 4, 7, 9),
    "69": (0, 4, 7, 9, 14),
    "6/9": (0, 4, 7, 9, 14),
    "m6": (0, 3, 7, 9),
    "m69": (0, 3, 7, 9, 14),
    "7": (0, 4, 7, 10),
    "maj7": (0, 4, 7, 11),
    "M7": (0, 4, 7, 11),
    "maj7#11": (0, 4, 7, 11, 18),
    "maj9#11": (0, 4, 7, 11, 14, 18),
    "m7": (0, 3, 7, 10),
    "min7": (0, 3, 7, 10),
    "mM7": (0, 3, 7, 11),
    "mmaj7": (0, 3, 7, 11),
    "add9": (0, 4, 7, 14),
    "madd9": (0, 3, 7, 14),
    "9": (0, 4, 7, 10, 14),
    "maj9": (0, 4, 7, 11, 14),
    "m9": (0, 3, 7, 10, 14),
    "m11": (0, 3, 7, 10, 14, 17),
    "11": (0, 5, 7, 10, 14),
    "13": (0, 4, 7, 10, 14, 21),
    "13sus4": (0, 5, 7, 10, 14, 21),
    "7b9": (0, 4, 7, 10, 13),
    "7#9": (0, 4, 7, 10, 15),
    "7sus4": (0, 5, 7, 10),
    "9sus4": (0, 5, 7, 10, 14),
}

_CHORD_RE = re.compile(
    r"^\s*([A-Ga-g])([#b]?)\s*([A-Za-z0-9#b+\-ø°]*)(?:/([A-Ga-g][#b]?))?\s*$"
)
_NOTE_RE = re.compile(r"^\s*([A-Ga-g])([#b]?)(-?\d+)\s*$")


def parse_key(key_str: str) -> KeyInfo:
    """Parse key strings like 'G minor', 'Gm', 'Eb major', 'F#m', 'C'."""
    raw = key_str.strip()
    if not raw:
        return KeyInfo("C major", "C", 0, "major", 0)

    tokens = raw.split()
    if len(tokens) >= 2:
        tonic_raw = tokens[0]
        mode_raw = tokens[1].lower()
        mode = "minor" if mode_raw.startswith("min") or mode_raw == "m" else "major"
    else:
        token = tokens[0]
        if len(token) > 1 and token.endswith("m") and not token.endswith("dim"):
            tonic_raw = token[:-1]
            mode = "minor"
        else:
            tonic_raw = token
            mode = "major"

    tonic_name = tonic_raw[0].upper() + (tonic_raw[1:] if len(tonic_raw) > 1 else "")
    if tonic_name not in NOTE_NAME_TO_PC:
        raise ValueError(f"Unknown key tonic: {key_str!r}")
    tonic_pc = NOTE_NAME_TO_PC[tonic_name]
    canonical = f"{tonic_name} {mode}"
    fifths = NAMED_KEY_FIFTHS.get(canonical, KEY_FIFTHS[(tonic_pc, mode)])
    return KeyInfo(
        name=canonical,
        tonic_name=tonic_name,
        tonic_pc=tonic_pc,
        mode=mode,
        fifths=fifths,
    )


def parse_chord(symbol: str) -> ParsedChord:
    """Parse a chord symbol like 'Gm', 'D7/F#', 'Ab', 'Cm7b5', 'BbMaj7'."""
    match = _CHORD_RE.match(symbol)
    if not match:
        raise ValueError(f"Cannot parse chord symbol: {symbol!r}")
    letter, accidental, qual_raw, bass_raw = match.groups()
    root_name = letter.upper() + accidental
    root_pc = NOTE_NAME_TO_PC[root_name]

    qual = qual_raw.replace("°", "o")
    if qual.lower() == "maj7" and qual != "M7":
        qual = "maj7"
    elif qual.lower() == "maj9":
        qual = "maj9"
    elif qual.lower() == "min7":
        qual = "m7"
    elif qual.lower() == "min":
        qual = "m"

    intervals = CHORD_QUALITY_INTERVALS.get(qual)
    if intervals is None:
        # Graceful fallback for extensions like 11, 13, alt
        if qual.startswith("m") and not qual.startswith("maj"):
            intervals = (0, 3, 7, 10) if "7" in qual or "9" in qual else (0, 3, 7)
        elif "dim" in qual or "o" in qual:
            intervals = (0, 3, 6, 9) if "7" in qual else (0, 3, 6)
        elif "aug" in qual or "+" in qual:
            intervals = (0, 4, 8)
        elif "7" in qual or "9" in qual or "13" in qual:
            intervals = (0, 4, 7, 10)
        else:
            intervals = (0, 4, 7)

    if bass_raw:
        bass_name = bass_raw[0].upper() + (bass_raw[1:] if len(bass_raw) > 1 else "")
        bass_pc = NOTE_NAME_TO_PC[bass_name]
    else:
        bass_name = root_name
        bass_pc = root_pc

    return ParsedChord(
        symbol=symbol.strip(),
        root_name=root_name,
        root_pc=root_pc,
        quality=qual,
        intervals=intervals,
        bass_pc=bass_pc,
        bass_name=bass_name,
    )


def note_name_to_midi(name: str) -> int:
    """Convert scientific pitch notation ('C4' -> 60, 'Bb3' -> 58, 'F#5' -> 78) to MIDI pitch."""
    match = _NOTE_RE.match(name)
    if not match:
        raise ValueError(f"Invalid note name: {name!r}")
    letter, accidental, octave_str = match.groups()
    pc = NOTE_NAME_TO_PC[letter.upper() + accidental]
    octave = int(octave_str)
    return (octave + 1) * 12 + pc


def spell_pitch(
    midi_pitch: int,
    key: Optional[KeyInfo] = None,
    chord: Optional[ParsedChord] = None,
) -> Tuple[str, int, int]:
    """Return MusicXML (step, alter, octave) with musically sensible enharmonic spelling.

    For example, in G minor (2 flats):
      - pitch class 10 -> ('B', -1) [Bb]
      - pitch class 3  -> ('E', -1) [Eb]
      - pitch class 6  -> ('F', 1)  [F#] (raised harmonic minor leading tone!)
      - pitch class 8  -> ('A', -1) [Ab] (Neapolitan bII!)
    """
    pc = midi_pitch % 12
    octave = (midi_pitch // 12) - 1

    # 1. Special handling for harmonic minor leading tone (e.g., F# in G minor, C# in D minor, B in C minor)
    if key is not None and key.mode == "minor" and pc == key.leading_tone_pc:
        # Leading tone should sit one letter below tonic
        letters = ("C", "D", "E", "F", "G", "A", "B")
        tonic_letter = key.tonic_name[0]
        lt_letter = letters[(letters.index(tonic_letter) - 1) % 7]
        lt_natural_pc = NOTE_NAME_TO_PC[lt_letter]
        alter = (pc - lt_natural_pc) % 12
        if alter > 6:
            alter -= 12
        if -1 <= alter <= 1:
            # Handle octave boundary if C -> B (e.g., B# vs C)
            if lt_letter == "B" and alter == 1 and pc == 0:
                octave -= 1
            return (lt_letter, alter, octave)

    # 2. If a chord root explicitly uses sharps or flats, honor its flavor for chord tones
    use_flats = key.prefers_flats if key is not None else False
    if chord is not None:
        if "b" in chord.root_name or "b" in chord.bass_name:
            use_flats = True
        elif "#" in chord.root_name or "#" in chord.bass_name:
            use_flats = False

    name = FLAT_NAMES[pc] if use_flats else SHARP_NAMES[pc]
    step = name[0]
    alter = 1 if name.endswith("#") else (-1 if name.endswith("b") else 0)
    return (step, alter, octave)


def midi_to_note_name(midi_pitch: int, key: Optional[KeyInfo] = None) -> str:
    step, alter, octave = spell_pitch(midi_pitch, key=key)
    acc = "#" if alter == 1 else ("b" if alter == -1 else "")
    return f"{step}{acc}{octave}"


def format_chord_from_pc(root_pc: int, quality: str, key: KeyInfo) -> str:
    names = FLAT_NAMES if key.prefers_flats else SHARP_NAMES
    return f"{names[root_pc % 12]}{quality}"


def estimate_key_from_pitches(pitches_and_weights: Iterable[Tuple[int, float]]) -> KeyInfo:
    """Estimate musical key using Krumhansl-Schmuckler pitch-class correlation."""
    hist = [0.0] * 12
    for pitch, weight in pitches_and_weights:
        hist[pitch % 12] += max(0.01, float(weight))

    total = sum(hist)
    if total <= 0:
        return parse_key("C major")

    def corr(profile: Sequence[float], shift: int) -> float:
        rotated = [hist[(i + shift) % 12] for i in range(12)]
        mean_x = sum(rotated) / 12.0
        mean_y = sum(profile) / 12.0
        num = sum((x - mean_x) * (y - mean_y) for x, y in zip(rotated, profile))
        den_x = sum((x - mean_x) ** 2 for x in rotated) ** 0.5
        den_y = sum((y - mean_y) ** 2 for y in profile) ** 0.5
        return num / (den_x * den_y) if den_x > 0 and den_y > 0 else -1.0

    best_score = -2.0
    best_pair = (0, "major")
    for tonic in range(12):
        maj_score = corr(KS_MAJOR_PROFILE, tonic)
        if maj_score > best_score:
            best_score = maj_score
            best_pair = (tonic, "major")
        min_score = corr(KS_MINOR_PROFILE, tonic)
        if min_score > best_score:
            best_score = min_score
            best_pair = (tonic, "minor")

    tonic_pc, mode = best_pair
    fifths = KEY_FIFTHS[(tonic_pc, mode)]
    key_name = FIFTHS_TO_MAJOR_KEY[fifths] if mode == "major" else FIFTHS_TO_MINOR_KEY[fifths]
    return parse_key(key_name)


def infer_chord_from_pitches(
    pitches_and_weights: Iterable[Tuple[int, float]],
    key: KeyInfo,
) -> str:
    """Infer the best-fitting chord symbol (triad or 7th) for a set of weighted pitches."""
    hist = [0.0] * 12
    lowest_pitch = 128
    for pitch, weight in pitches_and_weights:
        hist[pitch % 12] += max(0.05, float(weight))
        if pitch < lowest_pitch:
            lowest_pitch = pitch

    if sum(hist) <= 0:
        return format_chord_from_pc(key.tonic_pc, "" if key.mode == "major" else "m", key)

    candidates = (
        ("", (0, 4, 7)),
        ("m", (0, 3, 7)),
        ("7", (0, 4, 7, 10)),
        ("m7", (0, 3, 7, 10)),
        ("dim", (0, 3, 6)),
        ("maj7", (0, 4, 7, 11)),
    )
    bass_pc = lowest_pitch % 12 if lowest_pitch < 128 else -1
    scale_set = set(key.scale_pcs) | {key.leading_tone_pc}

    best_symbol = format_chord_from_pc(key.tonic_pc, "" if key.mode == "major" else "m", key)
    best_score = -1e9
    peak_w = max(hist)
    for root in range(12):
        for qual, ivs in candidates:
            pcs = {(root + iv) % 12 for iv in ivs}
            in_weight = sum(hist[pc] for pc in pcs)
            out_weight = sum(hist[pc] for pc in range(12) if pc not in pcs)
            score = in_weight * 1.4 - out_weight * 0.9
            if root == bass_pc:
                score += 0.45 * peak_w
            if root in scale_set:
                score += 0.15 * peak_w
            # Strongly penalize missing root or absent chord tones (e.g. don't call G-Bb-D an Ebmaj7!)
            if hist[root] <= 0.01:
                score -= 1.25 * peak_w
            missing_tones = sum(1 for pc in pcs if pc != root and hist[pc] <= 0.01)
            score -= missing_tones * 0.35 * peak_w
            if score > best_score:
                best_score = score
                best_symbol = format_chord_from_pc(root, qual, key)
    return best_symbol


def voice_lead_chord(
    chord: ParsedChord,
    center_midi: int = 56,
    max_span: int = 12,
    num_voices: int = 3,
    prev_voicing: Optional[Sequence[int]] = None,
    min_midi: int = 43,
    max_midi: int = 72,
) -> Tuple[int, ...]:
    """Choose a smooth, playable closed-position voicing near `prev_voicing` or `center_midi`."""
    pcs = list(dict.fromkeys((chord.root_pc + iv) % 12 for iv in chord.intervals))
    if len(pcs) > num_voices:
        # Keep root, 3rd, and 7th (or 5th)
        keep = [pcs[0], pcs[1], pcs[-1]]
        if num_voices >= 4 and len(pcs) >= 3:
            keep.insert(2, pcs[2])
        pcs = keep[:num_voices]

    target_center = sum(prev_voicing) / len(prev_voicing) if prev_voicing else float(center_midi)

    best_voicing: Optional[Tuple[int, ...]] = None
    best_cost = 1e9

    # Try inversions across octaves around target_center
    for inv in range(len(pcs)):
        rotated = pcs[inv:] + pcs[:inv]
        for base_oct in range(2, 6):
            notes: List[int] = []
            cur = base_oct * 12 + rotated[0]
            notes.append(cur)
            for pc in rotated[1:]:
                nxt = cur + ((pc - cur) % 12)
                if nxt == cur:
                    nxt += 12
                notes.append(nxt)
                cur = nxt
            if notes[0] < min_midi or notes[-1] > max_midi:
                continue
            if notes[-1] - notes[0] > max_span:
                continue
            mean_pitch = sum(notes) / len(notes)
            cost = abs(mean_pitch - target_center)
            if prev_voicing:
                # Reward minimal total voice movement
                paired = min(len(notes), len(prev_voicing))
                cost += 0.6 * sum(abs(notes[i] - prev_voicing[i]) for i in range(paired)) / paired
            if cost < best_cost:
                best_cost = cost
                best_voicing = tuple(notes)

    if best_voicing is not None:
        return best_voicing

    # Safe fallback centered on center_midi
    root = center_midi - ((center_midi - chord.root_pc) % 12)
    return tuple(sorted({root + iv for iv in chord.intervals[:num_voices] if iv <= max_span}))


def choose_bass_pitch(bass_pc: int, low: int = 33, high: int = 47) -> int:
    """Place a bass pitch class in a resonant piano bass register (A1..B2 by default)."""
    candidates = [oct_base + bass_pc for oct_base in range(24, 60, 12) if low <= oct_base + bass_pc <= high]
    if candidates:
        return candidates[0]
    pitch = 36 + bass_pc
    while pitch > high:
        pitch -= 12
    while pitch < low:
        pitch += 12
    return pitch


def transpose_chord_symbol(symbol: str, semitones: int, target_key: KeyInfo) -> str:
    """Transpose a chord symbol by `semitones` and spell cleanly for `target_key`."""
    if semitones % 12 == 0:
        return symbol
    parsed = parse_chord(symbol)
    names = FLAT_NAMES if target_key.prefers_flats else SHARP_NAMES
    new_root = names[(parsed.root_pc + semitones) % 12]
    if parsed.bass_pc != parsed.root_pc:
        new_bass = names[(parsed.bass_pc + semitones) % 12]
        return f"{new_root}{parsed.quality}/{new_bass}"
    return f"{new_root}{parsed.quality}"


def hand_span_semitones(pitches: Sequence[int]) -> int:
    if len(pitches) <= 1:
        return 0
    return max(pitches) - min(pitches)
