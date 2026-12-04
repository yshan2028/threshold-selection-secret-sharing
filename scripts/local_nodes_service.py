"""Small loopback-only TCP custodians for synthetic local preflight material."""
import asyncio
import hashlib
import json
import multiprocessing as mp
import socket
from dataclasses import dataclass

from threshold_rule import FIELD_PRIME

MAX_FRAME = 131072


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def share_digest(request, nonce, arm, share):
    return hashlib.sha256(encode([request, nonce, arm, share])).hexdigest()


def validate_bundle(response, node, request, nonce, expected):
    if not isinstance(response, dict) or response.get("ok") is not True:
        raise ValueError("Invalid response envelope.")
    if (type(response.get("node")) is not int or response["node"] != node
            or response.get("request") != request or response.get("nonce") != nonce):
        raise ValueError("Wrong node, request or nonce.")
    shares = response.get("shares")
    if not isinstance(shares, dict) or set(shares) != set(expected):
        raise ValueError("Missing or unexpected arm.")
    for arm, share in shares.items():
        if not isinstance(share, dict) or set(share) != {"x", "y"}:
            raise ValueError("Invalid share shape.")
        x, y = share["x"], share["y"]
        if (type(x) is not int or x != node or not isinstance(y, str)
                or not y.isascii() or not y.isdecimal() or len(y) > 39
                or str(int(y)) != y or not 0 <= int(y) < FIELD_PRIME):
            raise ValueError("Noncanonical or out-of-field share.")
        if share_digest(request, nonce, arm, share) != expected[arm]:
            raise ValueError("Share commitment mismatch.")
    return shares


async def rpc(node, payload, timeout):
    async def exchange():
        reader, writer = await asyncio.open_connection("127.0.0.1", node.port,
                                                       limit=MAX_FRAME)
        try:
            frame = encode(payload)
            if len(frame) > MAX_FRAME:
                raise ValueError("Request frame too large.")
            writer.write(frame)
            await writer.drain()
            frame = await reader.readline()
            if not frame or len(frame) > MAX_FRAME:
                raise ConnectionError("Missing or oversized response frame.")
            result = json.loads(frame)
            if not isinstance(result, dict):
                raise ValueError("Response is not an object.")
            return result
        finally:
            writer.close()
            await writer.wait_closed()
    return await asyncio.wait_for(exchange(), timeout)


async def serve(node_id, port, pipe):
    store = {}
    done = asyncio.Event()

    async def handler(reader, writer):
        response = None
        try:
            frame = await asyncio.wait_for(reader.readline(), 2)
            if not frame or len(frame) > MAX_FRAME:
                raise ValueError("Invalid request frame.")
            message = json.loads(frame)
            op = message["op"]
            if op == "prepare":
                store[message["request"]] = message
                response = {"ok": True, "node": node_id}
            elif op == "release":
                item = store.pop(message["request"])
                if item["nonce"] != message["nonce"]:
                    raise ValueError("Wrong nonce.")
                fault = item["fault"]
                await asyncio.sleep(fault["delay_ms"] / 1000)
                if fault["kind"] != "omission":
                    shares = item["shares"]
                    response = {"ok": True, "node": node_id,
                                "request": message["request"],
                                "nonce": message["nonce"], "shares": shares}
                    if fault["kind"] == "invalid_share":
                        response["shares"] = {
                            arm: {**s, "y": str((int(s["y"]) + 1) % FIELD_PRIME)}
                            for arm, s in shares.items()}
                    elif fault["kind"] == "duplicate_identity":
                        response["node"] = 2
            elif op == "shutdown":
                response = {"ok": True}
                done.set()
            else:
                raise ValueError("Unknown operation.")
        except (ValueError, KeyError, TypeError, asyncio.TimeoutError) as exc:
            response = {"ok": False, "error": type(exc).__name__}
        try:
            if response is not None:
                writer.write(encode(response))
                await writer.drain()
        except (ConnectionError, OSError):
            pass
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except (ConnectionError, OSError):
                pass

    server = await asyncio.start_server(handler, "127.0.0.1", port, limit=MAX_FRAME)
    pipe.send(server.sockets[0].getsockname()[1])
    pipe.close()
    async with server:
        await done.wait()


def child(node_id, port, pipe):
    asyncio.run(serve(node_id, port, pipe))


@dataclass
class Node:
    node_id: int
    port: int
    process: object

    @classmethod
    def start(cls, node_id, port=0):
        context = mp.get_context("spawn")
        receiver, sender = context.Pipe(duplex=False)
        process = context.Process(target=child, args=(node_id, port, sender),
                                  name=f"paper2-custodian-{node_id}")
        process.start()
        sender.close()
        try:
            if not receiver.poll(10):
                raise TimeoutError("Custodian did not become ready.")
            return cls(node_id, receiver.recv(), process)
        except BaseException:
            process.terminate()
            process.join(5)
            raise
        finally:
            receiver.close()

    def stop(self, force=False):
        if self.process.is_alive() and not force:
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=1) as sock:
                    sock.sendall(encode({"op": "shutdown"}))
                    sock.recv(MAX_FRAME)
            except OSError:
                pass
            self.process.join(2)
        if self.process.is_alive():
            self.process.terminate()
            self.process.join(5)
        if self.process.is_alive():
            self.process.kill()
            self.process.join(5)
        if self.process.is_alive():
            raise RuntimeError("Custodian did not stop.")
