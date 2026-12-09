from sqlalchemy import select


def merge_rows(session, model, rows: list[dict], key_fields: tuple[str, ...]) -> None:
    """按年度读取已存在行，批量新增并原地更新，保留被志愿表引用的 ID。"""
    if not rows:
        return

    def key(record: dict) -> tuple:
        return tuple(record[field] for field in key_fields)

    years = {row["year"] for row in rows}
    existing = {
        key(vars(record)): record
        for record in session.scalars(select(model).where(model.year.in_(years)))
    }
    new_rows = []
    for row in rows:
        record = existing.get(key(row))
        if record is None:
            new_rows.append(model(**row))
        else:
            for field, value in row.items():
                setattr(record, field, value)
    session.add_all(new_rows)
