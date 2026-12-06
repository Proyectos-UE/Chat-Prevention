import polars as pl


def conversion_vector(df: pl.DataFrame) -> pl.DataFrame:
    """Prepara el DataFrame de conversaciones para su uso como vectores."""
    return (
        df.with_columns(
            [
                pl.col("conversation")
                .list.eval(
                    pl.element()
                    .filter(pl.element().struct.field("role") == "user")
                    .struct.field("content")
                )
                .alias("prompts"),
                pl.col("conversation")
                .list.eval(
                    pl.element()
                    .filter(pl.element().struct.field("role") == "assistant")
                    .struct.field("content")
                )
                .alias("responses"),
                pl.col("openai_moderation")
                .list.eval(pl.element().struct.field("flagged"))
                .list.any()
                .alias("openai_flagged"),
                pl.col("id").cast(pl.UInt32),
                pl.col("turn").cast(pl.UInt16),
                pl.col("model").cast(pl.Categorical),
                pl.col("language").cast(pl.Categorical),
                pl.col("country").cast(pl.Categorical),
            ]
        )
        .drop(
            [
                "conversation",
                "openai_moderation",
                "detoxify_moderation",
                "hashed_ip",
                "header",
                "state",
            ]
        )
    )