#!/usr/bin/env python3
"""Check explicitly listed TCP ports on a host you are authorized to test."""

import argparse
import errno
import math
import socket
from concurrent.futures import ThreadPoolExecutor

DEFAULT_TIMEOUT = 1.0
MAX_WORKERS = 8


def parse_ports(value):
    """Validate a comma-separated list of TCP ports and remove duplicates."""
    try:
        ports = [int(part.strip()) for part in value.split(",")]
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "ports must be comma-separated integers, e.g. 22,80,443"
        ) from exc

    if not ports or any(not 1 <= port <= 65535 for port in ports):
        raise argparse.ArgumentTypeError("ports must be between 1 and 65535")

    return list(dict.fromkeys(ports))


def parse_timeout(value):
    """Accept only finite, positive socket timeouts in seconds."""
    try:
        timeout = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("timeout must be a number") from exc

    if not math.isfinite(timeout) or not 0.1 <= timeout <= 10:
        raise argparse.ArgumentTypeError("timeout must be between 0.1 and 10 seconds")

    return timeout


def check_port(family, address, port, timeout):
    """Return the TCP connection status for one port."""
    endpoint = (address[0], port, *address[2:])

    try:
        with socket.socket(family, socket.SOCK_STREAM) as connection:
            connection.settimeout(timeout)
            connection.connect(endpoint)
        return port, "open"
    except ConnectionRefusedError:
        return port, "closed"
    except socket.timeout:
        return port, "timed out"
    except OSError as exc:
        if exc.errno == errno.ECONNREFUSED:
            return port, "closed"
        return port, f"unreachable ({exc.strerror or exc})"


def main():
    parser = argparse.ArgumentParser(
        description="Check TCP ports on an authorized host."
    )
    parser.add_argument(
        "-H", "--host", required=True, help="target hostname or IP address"
    )
    parser.add_argument(
        "-P", "--ports", required=True, type=parse_ports,
        help="comma-separated TCP ports, e.g. 22,80,443",
    )
    parser.add_argument(
        "-t", "--timeout", type=parse_timeout, default=DEFAULT_TIMEOUT,
        help="connection timeout in seconds (default: 1)",
    )
    args = parser.parse_args()

    try:
        family, _, _, _, address = socket.getaddrinfo(
            args.host, 0, type=socket.SOCK_STREAM
        )[0]
    except (socket.gaierror, IndexError) as exc:
        parser.exit(1, f"Unable to resolve host {args.host}: {exc}\n")

    print(f"Scan results for {args.host} ({address[0]})")

    try:
        with ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(args.ports))) as pool:
            results = pool.map(
                lambda port: check_port(family, address, port, args.timeout),
                args.ports,
            )
            for port, status in results:
                print(f"{port}/tcp: {status}")
    except KeyboardInterrupt:
        print("\nScan cancelled.")
        return 130

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
