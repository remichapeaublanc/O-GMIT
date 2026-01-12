"""
O-GMIT B2 Prep - LTC Audio Decoder
==================================
Extraction de timecode LTC (Linear Time Code) depuis les pistes audio.

Utilise:
- PyAV pour extraction audio rapide (bindings FFmpeg)
- libltc via ctypes pour décodage du signal LTC

v4.2.0 - 2026-01-12 - Implémentation initiale
"""

import ctypes
import ctypes.util
import logging
import os
from typing import Optional, List, Tuple

logger = logging.getLogger(__name__)

# =============================================================================
# Chargement de libltc
# =============================================================================

_libltc = None
_libltc_available = False


def _load_libltc():
    """Charge la bibliothèque libltc."""
    global _libltc, _libltc_available

    if _libltc is not None:
        return _libltc_available

    # Chemins possibles pour libltc
    lib_paths = [
        "libltc.so.11",  # Debian/Ubuntu standard
        "libltc.so",
        "/usr/lib/x86_64-linux-gnu/libltc.so.11",
        "/usr/lib/libltc.so.11",
    ]

    # Essayer ctypes.util.find_library d'abord
    lib_name = ctypes.util.find_library("ltc")
    if lib_name:
        lib_paths.insert(0, lib_name)

    for path in lib_paths:
        try:
            _libltc = ctypes.CDLL(path)
            _libltc_available = True
            logger.info(f"[LTC] libltc chargée depuis: {path}")
            _setup_libltc_functions()
            return True
        except OSError:
            continue

    logger.warning("[LTC] libltc non trouvée - extraction LTC désactivée")
    _libltc_available = False
    return False


# =============================================================================
# Structures ctypes pour libltc
# =============================================================================

LTC_FRAME_BIT_COUNT = 80


class LTCFrame(ctypes.Structure):
    """Structure LTC frame (80 bits encodés en 10 octets)."""
    _fields_ = [
        ("data", ctypes.c_ubyte * 10),
    ]


class LTCFrameExt(ctypes.Structure):
    """Structure étendue avec informations de décodage."""
    _fields_ = [
        ("ltc", LTCFrame),
        ("off_start", ctypes.c_longlong),
        ("off_end", ctypes.c_longlong),
        ("reverse", ctypes.c_int),
        ("biphase_tics", ctypes.c_float * LTC_FRAME_BIT_COUNT),
        ("sample_min", ctypes.c_ubyte),
        ("sample_max", ctypes.c_ubyte),
        ("volume", ctypes.c_double),
    ]


class SMPTETimecode(ctypes.Structure):
    """Structure timecode SMPTE."""
    _fields_ = [
        ("timezone", ctypes.c_char * 6),
        ("years", ctypes.c_ubyte),
        ("months", ctypes.c_ubyte),
        ("days", ctypes.c_ubyte),
        ("hours", ctypes.c_ubyte),
        ("mins", ctypes.c_ubyte),
        ("secs", ctypes.c_ubyte),
        ("frame", ctypes.c_ubyte),
    ]


def _setup_libltc_functions():
    """Configure les signatures des fonctions libltc."""
    global _libltc

    if _libltc is None:
        return

    # ltc_decoder_create(int apv, int queue_size) -> LTCDecoder*
    _libltc.ltc_decoder_create.argtypes = [ctypes.c_int, ctypes.c_int]
    _libltc.ltc_decoder_create.restype = ctypes.c_void_p

    # ltc_decoder_free(LTCDecoder* d) -> int
    _libltc.ltc_decoder_free.argtypes = [ctypes.c_void_p]
    _libltc.ltc_decoder_free.restype = ctypes.c_int

    # ltc_decoder_write(LTCDecoder* d, ltcsnd_sample_t* buf, size_t size, ltc_off_t posinfo)
    _libltc.ltc_decoder_write.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_ubyte),
        ctypes.c_size_t,
        ctypes.c_longlong
    ]
    _libltc.ltc_decoder_write.restype = None

    # ltc_decoder_read(LTCDecoder* d, LTCFrameExt* frame) -> int
    _libltc.ltc_decoder_read.argtypes = [ctypes.c_void_p, ctypes.POINTER(LTCFrameExt)]
    _libltc.ltc_decoder_read.restype = ctypes.c_int

    # ltc_frame_to_time(SMPTETimecode* stime, LTCFrame* frame, int flags)
    _libltc.ltc_frame_to_time.argtypes = [
        ctypes.POINTER(SMPTETimecode),
        ctypes.POINTER(LTCFrame),
        ctypes.c_int
    ]
    _libltc.ltc_frame_to_time.restype = None

    # ltc_decoder_queue_length(LTCDecoder* d) -> int
    _libltc.ltc_decoder_queue_length.argtypes = [ctypes.c_void_p]
    _libltc.ltc_decoder_queue_length.restype = ctypes.c_int


# =============================================================================
# Décodage LTC
# =============================================================================

def decode_ltc_from_samples(
    samples: bytes,
    sample_rate: int = 48000,
    fps: float = 25.0,
    min_frames: int = 2
) -> Optional[str]:
    """
    Décode le timecode LTC depuis des samples audio bruts.

    Args:
        samples: Données audio en format unsigned 8-bit mono
        sample_rate: Fréquence d'échantillonnage
        fps: Framerate vidéo (pour calcul apv)
        min_frames: Nombre minimum de frames LTC consécutives pour valider

    Returns:
        Timecode au format "HH:MM:SS:FF" ou None si pas de LTC détecté
    """
    if not _load_libltc():
        return None

    if not samples or len(samples) < 1000:
        return None

    # Calculer apv (audio-frames per video frame)
    # apv = sample_rate / fps
    apv = int(sample_rate / fps)

    # Créer le décodeur
    decoder = _libltc.ltc_decoder_create(apv, 32)
    if not decoder:
        logger.error("[LTC] Échec création décodeur")
        return None

    try:
        # Convertir samples en buffer ctypes
        sample_array = (ctypes.c_ubyte * len(samples)).from_buffer_copy(samples)

        # Alimenter le décodeur
        _libltc.ltc_decoder_write(
            decoder,
            sample_array,
            len(samples),
            0  # position de départ
        )

        # Lire les frames décodées
        frame_ext = LTCFrameExt()
        timecodes = []

        while _libltc.ltc_decoder_read(decoder, ctypes.byref(frame_ext)) > 0:
            # Convertir en timecode SMPTE
            smpte = SMPTETimecode()
            _libltc.ltc_frame_to_time(
                ctypes.byref(smpte),
                ctypes.byref(frame_ext.ltc),
                0  # flags
            )

            tc = f"{smpte.hours:02d}:{smpte.mins:02d}:{smpte.secs:02d}:{smpte.frame:02d}"
            timecodes.append(tc)

        # Valider: on veut au moins min_frames frames consécutives
        if len(timecodes) >= min_frames:
            # Retourner le premier timecode trouvé
            logger.debug(f"[LTC] {len(timecodes)} frames décodées, premier TC: {timecodes[0]}")
            return timecodes[0]

        return None

    finally:
        _libltc.ltc_decoder_free(decoder)


# =============================================================================
# Extraction audio avec PyAV
# =============================================================================

def extract_audio_channel(
    file_path: str,
    duration_seconds: float = 3.0,
    channel_index: int = 0,
    target_sample_rate: int = 48000
) -> Optional[bytes]:
    """
    Extrait un canal audio d'un fichier vidéo en format 8-bit mono.

    Args:
        file_path: Chemin du fichier vidéo
        duration_seconds: Durée à extraire depuis le début
        channel_index: Index du canal (0=left, 1=right)
        target_sample_rate: Sample rate de sortie

    Returns:
        Données audio en unsigned 8-bit mono, ou None si échec
    """
    try:
        import av
        import numpy as np
    except ImportError as e:
        logger.warning(f"[LTC] PyAV ou numpy non disponible: {e}")
        return None

    if not os.path.exists(file_path):
        return None

    try:
        container = av.open(file_path)

        # Trouver le premier stream audio
        audio_stream = None
        for stream in container.streams:
            if stream.type == 'audio':
                audio_stream = stream
                break

        if audio_stream is None:
            logger.debug(f"[LTC] Pas de stream audio dans {file_path}")
            container.close()
            return None

        # Calculer le nombre de samples à extraire
        source_rate = audio_stream.rate or 48000
        samples_needed = int(duration_seconds * source_rate)

        # Décoder l'audio
        all_samples = []
        total_samples = 0

        for frame in container.decode(audio=0):
            # Convertir en numpy array
            audio_array = frame.to_ndarray()

            # Détecter le nombre de canaux depuis le layout du frame
            # layout.channels est un tuple de AudioChannel, pas un int
            if hasattr(frame, 'layout') and hasattr(frame.layout, 'channels'):
                frame_channels = len(frame.layout.channels)
            else:
                frame_channels = 1

            # audio_array shape: (channels, samples) ou (samples,) ou (1, samples*channels) entrelacé
            if audio_array.ndim == 1:
                # Mono ou entrelacé en 1D
                if frame_channels > 1:
                    # Audio entrelacé: [L, R, L, R, ...] -> extraire le bon canal
                    channel_data = audio_array[channel_index::frame_channels]
                else:
                    channel_data = audio_array
            elif audio_array.ndim == 2:
                array_channels = audio_array.shape[0]

                if array_channels == 1 and frame_channels > 1:
                    # Format (1, N) mais audio entrelacé: dé-entrelacer
                    flat_data = audio_array[0]
                    channel_data = flat_data[channel_index::frame_channels]
                elif array_channels >= frame_channels:
                    # Format planar standard (channels, samples)
                    actual_idx = min(channel_index, array_channels - 1)
                    channel_data = audio_array[actual_idx]
                else:
                    # Fallback
                    channel_data = audio_array[0]
            else:
                continue

            all_samples.append(channel_data)
            total_samples += len(channel_data)

            if total_samples >= samples_needed:
                break

        container.close()

        if not all_samples:
            return None

        # Concaténer tous les samples
        audio_data = np.concatenate(all_samples)[:samples_needed]

        # Resampler si nécessaire
        if source_rate != target_sample_rate:
            # Resampling simple par interpolation
            ratio = target_sample_rate / source_rate
            new_length = int(len(audio_data) * ratio)
            indices = np.linspace(0, len(audio_data) - 1, new_length)
            audio_data = np.interp(indices, np.arange(len(audio_data)), audio_data)

        # Normaliser en float [-1, 1]
        if audio_data.dtype in [np.int16, np.int32]:
            audio_data = audio_data.astype(np.float32) / np.iinfo(audio_data.dtype).max
        elif audio_data.dtype == np.float64:
            audio_data = audio_data.astype(np.float32)

        # Convertir en unsigned 8-bit (format attendu par libltc)
        # libltc attend des samples centrés sur 128
        audio_u8 = ((audio_data * 127) + 128).astype(np.uint8)

        return audio_u8.tobytes()

    except Exception as e:
        logger.warning(f"[LTC] Erreur extraction audio {file_path}: {e}")
        return None


# =============================================================================
# API principale
# =============================================================================

def extract_ltc_timecode(
    file_path: str,
    duration_seconds: float = 3.0,
    channels_to_check: List[str] = None,
    sample_rate: int = 48000,
    min_confidence_frames: int = 2
) -> Tuple[Optional[str], Optional[int]]:
    """
    Extrait le timecode LTC depuis les pistes audio d'un fichier vidéo.

    Args:
        file_path: Chemin du fichier vidéo
        duration_seconds: Durée audio à analyser (début du fichier)
        channels_to_check: Liste des canaux à vérifier ("left", "right", "all")
        sample_rate: Sample rate pour le décodage
        min_confidence_frames: Nombre min de frames LTC consécutives pour valider

    Returns:
        Tuple (timecode, ltc_channel):
        - timecode: "HH:MM:SS:FF" ou None si pas de LTC détecté
        - ltc_channel: Index du canal contenant le LTC (0=left, 1=right) ou None
    """
    if channels_to_check is None:
        channels_to_check = ["left", "right"]

    # Mapper noms de canaux vers indices
    channel_map = {
        "left": 0,
        "right": 1,
        "all": -1,  # Signifie: essayer tous les canaux
    }

    # Construire la liste des indices à tester
    indices_to_test = []
    for ch in channels_to_check:
        ch_lower = ch.lower()
        if ch_lower == "all":
            indices_to_test.extend([0, 1, 2, 3])  # Jusqu'à 4 canaux
        elif ch_lower in channel_map:
            indices_to_test.append(channel_map[ch_lower])
        else:
            # Essayer de parser comme entier
            try:
                indices_to_test.append(int(ch))
            except ValueError:
                pass

    # Supprimer les doublons en gardant l'ordre
    seen = set()
    indices_to_test = [x for x in indices_to_test if not (x in seen or seen.add(x))]

    # Tester chaque canal
    for channel_idx in indices_to_test:
        samples = extract_audio_channel(
            file_path,
            duration_seconds=duration_seconds,
            channel_index=channel_idx,
            target_sample_rate=sample_rate
        )

        if samples:
            timecode = decode_ltc_from_samples(
                samples,
                sample_rate=sample_rate,
                min_frames=min_confidence_frames
            )

            if timecode:
                logger.info(f"[LTC] Timecode trouvé sur canal {channel_idx}: {timecode}")
                return (timecode, channel_idx)

    return (None, None)


def is_ltc_available() -> bool:
    """Vérifie si l'extraction LTC est disponible."""
    return _load_libltc()
