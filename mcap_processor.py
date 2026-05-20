from __future__ import annotations

import struct
from collections.abc import Callable, Iterator
from typing import Any

import cv2
import numpy as np
from mcap.reader import make_reader
from mcap_ros2.decoder import DecoderFactory

# MCAP log_time / publish_time are in nanoseconds
NS_PER_SECOND = 1_000_000_000

# ROS 2 sensor_msgs message type names to watch for
IMAGE_MSG_TYPE = "sensor_msgs/msg/Image"
COMPRESSED_IMAGE_MSG_TYPE = "sensor_msgs/msg/CompressedImage"

# OpenCV-compatible ROS image encodings (no conversion needed)
DIRECT_CV_ENCODINGS = {
    "bgr8": None,
    "bgra8": None,
    "rgb8": None,
    "rgba8": None,
    "mono8": None,
    "8UC1": None,
    "8UC3": None,
    "8UC4": None,
}

# ROS encoding -> cv2 color conversion code for BGR output
ENCODING_CONVERSIONS = {
    "rgb8": cv2.COLOR_RGB2BGR,
    "rgba8": cv2.COLOR_RGBA2BGR,
    "bgra8": cv2.COLOR_BGRA2BGR,
}


def _ros_image_to_bgr(decoded: Any) -> np.ndarray:
    encoding = decoded.encoding
    height = decoded.height
    width = decoded.width
    data = decoded.data

    if encoding == "bgr8":
        return np.frombuffer(data, dtype=np.uint8).reshape((height, width, 3))
    if encoding == "bgra8":
        img = np.frombuffer(data, dtype=np.uint8).reshape((height, width, 4))
        return cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
    if encoding == "rgb8":
        img = np.frombuffer(data, dtype=np.uint8).reshape((height, width, 3))
        return cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
    if encoding == "rgba8":
        img = np.frombuffer(data, dtype=np.uint8).reshape((height, width, 4))
        return cv2.cvtColor(img, cv2.COLOR_RGBA2BGR)
    if encoding in ("mono8", "8UC1"):
        return np.frombuffer(data, dtype=np.uint8).reshape((height, width))
    if encoding == "16UC1":
        img = np.frombuffer(data, dtype=np.uint16).reshape((height, width))
        scaled = (img / 256).astype(np.uint8)
        return scaled
    if encoding == "8UC3":
        return np.frombuffer(data, dtype=np.uint8).reshape((height, width, 3))
    if encoding == "8UC4":
        img = np.frombuffer(data, dtype=np.uint8).reshape((height, width, 4))
        return cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)

    raise ValueError(f"Unsupported image encoding: {encoding}")


def _encode_jpeg(image: np.ndarray, quality: int = 90) -> bytes:
    success, jpeg_bytes = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not success:
        raise RuntimeError("Failed to encode image to JPEG")
    return jpeg_bytes.tobytes()


def _extract_timestamp_ns(decoded: Any, message_publish_time: int) -> int:
    try:
        sec = decoded.header.stamp.sec
        nanosec = decoded.header.stamp.nanosec
        return sec * NS_PER_SECOND + nanosec
    except Exception:
        return message_publish_time


def _iter_sampled_bgr_frames(
    mcap_path: str,
    sample_rate: float,
    progress_callback: Callable[[int, int], None] | None = None,
) -> Iterator[tuple[int, int, np.ndarray]]:
    """Yield (index, timestamp_ns, bgr_image) for sampled frames."""
    interval_ns = int(NS_PER_SECOND / sample_rate)
    last_sampled_ns = -interval_ns
    frame_index = 0
    image_count = 0

    with open(mcap_path, "rb") as f:
        reader = make_reader(f, decoder_factories=[DecoderFactory()])

        for schema, channel, message, decoded in reader.iter_decoded_messages():
            schema_name: str = schema.name
            if schema_name not in (IMAGE_MSG_TYPE, COMPRESSED_IMAGE_MSG_TYPE):
                continue

            timestamp_ns = _extract_timestamp_ns(decoded, message.publish_time)

            if timestamp_ns - last_sampled_ns < interval_ns:
                continue

            image_count += 1

            try:
                if schema_name == COMPRESSED_IMAGE_MSG_TYPE:
                    img_array = np.frombuffer(decoded.data, dtype=np.uint8)
                    bgr = cv2.imdecode(img_array, cv2.IMREAD_COLOR)
                    if bgr is None:
                        continue
                else:
                    bgr = _ros_image_to_bgr(decoded)
            except Exception:
                continue

            last_sampled_ns = timestamp_ns
            frame_index += 1

            if progress_callback:
                progress_callback(frame_index, total=0)

            yield frame_index, timestamp_ns, bgr

    if progress_callback:
        progress_callback(frame_index, total=image_count)


def sample_mcap_to_jpeg_list(
    mcap_path: str,
    sample_rate: float,
    progress_callback: Callable[[int, int], None] | None = None,
) -> list[tuple[str, bytes]]:
    """Process MCAP file, return list of (filename, jpeg_bytes)."""
    results: list[tuple[str, bytes]] = []

    for idx, ts_ns, bgr in _iter_sampled_bgr_frames(mcap_path, sample_rate, progress_callback):
        jpeg_bytes = _encode_jpeg(bgr)
        filename = f"frame_{idx:06d}.jpg"
        results.append((filename, jpeg_bytes))

    return results
