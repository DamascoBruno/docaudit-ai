import logging
import time
from dataclasses import dataclass

import httpx

from app.services.validator import sanitize_digits

logger = logging.getLogger(__name__)

BRASILAPI_CNPJ_URL = "https://brasilapi.com.br/api/cnpj/v1/{cnpj}"
CACHE_TTL_SECONDS = 60 * 60 * 6  # 6 hours


@dataclass
class CnpjLookupResult:
    cnpj: str
    found: bool
    is_active: bool
    status_label: str | None = None
    razao_social: str | None = None
    error: str | None = None


_cache: dict[str, tuple[float, CnpjLookupResult]] = {}


def clear_cnpj_cache() -> None:
    _cache.clear()


async def lookup_cnpj_status(
    cnpj: str | None,
    timeout_seconds: float = 3.5,
) -> CnpjLookupResult | None:
    """
    Queries BrasilAPI (free Receita Federal mirror) to check if a Brazilian CNPJ is ATIVA.
    Returns None on transient network/5xx errors so the pipeline never fails when BrasilAPI is offline.
    """
    digits = sanitize_digits(cnpj)
    if len(digits) != 14:
        return None

    now = time.monotonic()
    cached = _cache.get(digits)
    if cached and (now - cached[0]) < CACHE_TTL_SECONDS:
        return cached[1]

    url = BRASILAPI_CNPJ_URL.format(cnpj=digits)
    try:
        async with httpx.AsyncClient(timeout=timeout_seconds) as client:
            resp = await client.get(url, headers={"Accept": "application/json"})

        if resp.status_code == 404:
            result = CnpjLookupResult(
                cnpj=digits,
                found=False,
                is_active=False,
                status_label="NAO_ENCONTRADO",
            )
            _cache[digits] = (now, result)
            return result

        if resp.status_code != 200:
            logger.warning("BrasilAPI CNPJ lookup returned HTTP %s for %s", resp.status_code, digits)
            return None

        payload = resp.json()
        raw_status = str(payload.get("descricao_situacao_cadastral") or "").strip().upper()
        # Receita Federal code 2 == ATIVA
        situacao_code = payload.get("situacao_cadastral")
        is_active = raw_status == "ATIVA" or situacao_code == 2
        result = CnpjLookupResult(
            cnpj=digits,
            found=True,
            is_active=is_active,
            status_label=raw_status or str(situacao_code or "DESCONHECIDA"),
            razao_social=payload.get("razao_social"),
        )
        _cache[digits] = (now, result)
        return result
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("BrasilAPI CNPJ lookup skipped due to network error: %s", exc)
        return None
