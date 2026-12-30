"""Decide whether the selected Markdown needs paging, without writing indexes."""

import json


def unknown(reason):
    return dict(status="unknown", reason=reason, message=(
        "Contexto disponível desconhecido. Os documentos foram preservados. "
        "Consulte a medição atual do ambiente antes de decidir se precisa fatiar."))


def assess(args, api, review, initial, count, validate):
    folder = review.scope(args.feature)

    def documents():
        return {p: api.layout.read(p) for p in api.sources() if api.profiles.includes(folder, p)}

    originals = documents()
    if not folder or not any(data.strip() for p, data in originals.items() if folder in p.parents):
        return dict(status="empty", message="Nenhum documento Markdown com conteúdo na especificação selecionada.")
    # Page size only matters when paging. A small document may still fit when
    # the remaining context is smaller than the configured minimum page.
    try:
        resolved = api.budget.resolve(args, initial[1])
        room = resolved["available_ctx"]
        page = resolved["slice_budget"]
    except api.budget.ContextPressure as pressure:
        resolved = pressure.context
        room = None if resolved["used_tokens"] is None else resolved["available"] + 1
        page = None
    details = dict(feature=str(folder), model=initial[0], harness=args.origin, tokenizer=args.tokenizer,
                   effective_ctx=resolved["effective_ctx"], used_tokens=resolved["used_tokens"],
                   reserve_budget=resolved["reserve_budget"], available_ctx=room,
                   files=len(originals), slice_budget=page)
    if room is None:
        return {**unknown("missing_usage"), **details}

    # Include the cost of retaining a source label and a separator for each
    # logical document. Existing indexes and generated parts are never counted twice.
    size = 0
    for path, data in originals.items():
        data.decode("utf-8")
        label = json.dumps(str(path), ensure_ascii=False).encode()
        size += count(b"--- " + label + b" ---\n" + data + b"\n")
    validate()
    if documents() != originals or review.scope(args.feature) != folder:
        raise ValueError("Specification changed during assessment. Retry")
    details["document_tokens"] = size
    if size < room:
        prefix = "Pela estimativa disponível, a" if args.tokenizer == "utf8-bytes-estimate" else "A"
        return dict(details, status="fits", message=(
            prefix + " especificação cabe no contexto atual. Você pode desenvolver sem fatiar. "
            "A avaliação verifica espaço, sem certificar os requisitos."))
    message = ("A especificação excede o espaço de leitura integral. Use fatias." if page else
               "Contexto insuficiente até para a página mínima. Os documentos foram preservados.")
    return dict(details, status="slice", message=message)
