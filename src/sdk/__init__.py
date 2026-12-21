# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 the OpenBridge author. Licensed under the Apache License, Version 2.0
# (LICENSES/Apache-2.0.txt). Standalone partner SDK — zero imports from AGPL OpenBridge core.
"""OpenBridge Partner SDK (Apache-2.0): out-of-process JSON-RPC 2.0 adapter contract."""

from .adapter_contract import (
    CONTRACT_METHODS,
    CONTRACT_VERSION,
    ERR_ACTION_FAILED,
    ERR_BLOCKED,
    ERR_UNAVAILABLE,
    ERR_UNDO_EMPTY,
    INTERNAL_ERROR,
    INVALID_PARAMS,
    INVALID_REQUEST,
    JSONRPC_VERSION,
    METHOD_NOT_FOUND,
    PARSE_ERROR,
    AdapterBlockedError,
    AdapterContractError,
    AdapterUnavailableError,
    AdapterUndoError,
    OutOfProcessAdapterHost,
    PartnerAdapter,
    certify_adapter,
    dispatch_jsonrpc,
    serve_adapter_stdio,
)

__all__ = [
    'CONTRACT_METHODS',
    'CONTRACT_VERSION',
    'ERR_ACTION_FAILED',
    'ERR_BLOCKED',
    'ERR_UNAVAILABLE',
    'ERR_UNDO_EMPTY',
    'INTERNAL_ERROR',
    'INVALID_PARAMS',
    'INVALID_REQUEST',
    'JSONRPC_VERSION',
    'METHOD_NOT_FOUND',
    'PARSE_ERROR',
    'AdapterBlockedError',
    'AdapterContractError',
    'AdapterUnavailableError',
    'AdapterUndoError',
    'OutOfProcessAdapterHost',
    'PartnerAdapter',
    'certify_adapter',
    'dispatch_jsonrpc',
    'serve_adapter_stdio',
]
