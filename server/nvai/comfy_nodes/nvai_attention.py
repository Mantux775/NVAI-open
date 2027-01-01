"""NVAI-open: INT8-Attention mit Beleg (seit 1.8.3).

Macht dasselbe wie ComfyUIs Knoten „Model Attention Backend“ mit „comfy kitchen attention“, zählt aber jeden Aufruf des
Kerns und meldet nach jedem Abtasten, ob und wie oft er gerechnet hat. Bisher sah man nur, dass INT8 angefordert war;
ein Tester auf einer Radeon (RDNA 4) fand keinen Beleg, dass der Kern wirklich lief, nur ComfyUIs Startwarnung zur
Flash-Attention (die gilt der Standard-Attention, etwa im VAE, nicht diesem Kern).

Scheitert der Kern bei einem Aufruf mit einer Ausnahme, rechnet dieser und jeder weitere Aufruf des Laufs mit
PyTorch-Attention weiter, und der Grund steht im Bericht (vorher brach der ganze Auftrag ab). Bericht: eine Logzeile
„[NVAI] attention {…}“ und eine Websocket-Nachricht „nvai_attention“ an den Auftraggeber (NVAI-open, comfy.py).
"""
import json
import logging
import time

import comfy.ldm.modules.attention as attn_mod
import comfy.patcher_extension as patcher_extension

KITCHEN = "comfy_kitchen_int8"


def _report(tag, backend, delta, error, seconds):
    rep = {"tag": tag, "backend": backend, "int8_calls": delta["int8"], "pytorch_calls": delta["pytorch"],
           "errors": delta["errors"], "error": error, "seconds": round(seconds, 1)}
    logging.info("[NVAI] attention %s", json.dumps(rep))
    try:
        from server import PromptServer
        ps = PromptServer.instance
        ps.send_sync("nvai_attention", rep, ps.client_id)
    except Exception:  # noqa: BLE001 - der Bericht darf den Lauf nie stören
        pass


class NVAIAttentionBackend:
    """Wie ModelAttentionBackend, dazu Zählen, Rückfall auf PyTorch bei einer Ausnahme und Bericht je Abtasten."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "model": ("MODEL",),
            "attention": (["comfy kitchen attention", "pytorch attention"], {"default": "comfy kitchen attention"}),
            "tag": ("STRING", {"default": ""}),
        }}

    RETURN_TYPES = ("MODEL",)
    FUNCTION = "patch"
    CATEGORY = "NVAI"
    DESCRIPTION = "INT8 attention like Model Attention Backend, counted and reported to NVAI-open after sampling."

    def patch(self, model, attention, tag=""):
        choice = attention or "comfy kitchen attention"
        want = KITCHEN if choice == "comfy kitchen attention" else "pytorch"
        pytorch = attn_mod.get_attention_function("pytorch", None)
        base = attn_mod.get_attention_function(want, None)
        backend = want
        if base is None:
            logging.warning("[NVAI] attention %s: '%s' is unavailable here, using PyTorch attention", tag, choice)
            base, backend = pytorch, "pytorch (kitchen unavailable)"
        stats = {"int8": 0, "pytorch": 0, "errors": 0}
        state = {"error": "", "broken": False}

        def _fallback(args, kwargs):
            stats["pytorch"] += 1
            return pytorch(*args, **kwargs)

        def counted(*args, **kwargs):
            if backend != KITCHEN:
                stats["pytorch"] += 1
                return base(*args, **kwargs)
            if state["broken"] and pytorch is not None:
                return _fallback(args, kwargs)
            q = args[0] if args else None
            # Der Kern selbst rechnet fp32 ohne niedrige Genauigkeit mit PyTorch (comfy.ldm.modules.attention)
            if kwargs.get("low_precision_attention", True) is False and str(getattr(q, "dtype", "")) == "torch.float32":
                stats["pytorch"] += 1
                return base(*args, **kwargs)
            try:
                out = base(*args, **kwargs)
            except Exception as e:  # noqa: BLE001
                if pytorch is None:
                    raise
                stats["errors"] += 1
                state["broken"] = True
                state["error"] = f"{type(e).__name__}: {e}"[:300]
                logging.warning("[NVAI] attention %s: the INT8 kernel failed, continuing with PyTorch attention: %s",
                                tag, state["error"])
                return _fallback(args, kwargs)
            stats["int8"] += 1
            return out

        container = getattr(base, "container_function", None)
        if container is not None:
            def counted_containers(*args, **kwargs):
                # q, k, v kommen als Behälter, die der Kern selbst leert: ein Rückfall ginge danach nicht mehr
                out = container(*args, **kwargs)
                stats["int8" if backend == KITCHEN else "pytorch"] += 1
                return out
            if backend == KITCHEN:
                def note():
                    stats["int8"] += 1
                counted_containers.nvai_int8 = note  # NVAIImageFast ruft denselben Kern selbst und zählt so mit
            counted.container_function = counted_containers

        def outer(executor, *args, **kwargs):
            before = dict(stats)
            t0 = time.perf_counter()
            try:
                return executor(*args, **kwargs)
            finally:
                delta = {k: stats[k] - before[k] for k in stats}
                _report(tag, backend, delta, state["error"], time.perf_counter() - t0)

        m = model.clone()
        m.set_model_optimized_attention(counted)
        m.add_wrapper_with_key(patcher_extension.WrappersMP.OUTER_SAMPLE, f"nvai_attention_{tag}", outer)
        return (m,)


NODE_CLASS_MAPPINGS = {"NVAIAttentionBackend": NVAIAttentionBackend}
NODE_DISPLAY_NAME_MAPPINGS = {"NVAIAttentionBackend": "NVAI Attention Backend (counted)"}
