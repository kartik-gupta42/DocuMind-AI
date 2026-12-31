"""BM25 with positive Robertson IDF and authorized scope-specific statistics."""

from sqlalchemy import text

# Unnest only the bounded query. Postings stay in PostgreSQL, with no per-user
# text cache to invalidate. Get document frequency before applying phrase filters.
BM25 = text("""
WITH corpus AS NOT MATERIALIZED (
  SELECT c.id, c.term_counts, c.token_count, c.lexemes
  FROM document_chunks c
  JOIN document_pages p ON p.id=c.page_id
  JOIN documents d ON d.id=p.document_id
  WHERE d.owner_id=:owner AND d.status='ready'
    AND (CAST(:media AS text) IS NULL OR d.media_type=:media)
    AND (CAST(:page AS integer) IS NULL OR p.page_number=:page)
    AND (CAST(:doc AS uuid) IS NULL OR d.id=:doc)
), stats AS (
  SELECT count(*) AS n, greatest(avg(token_count),1)::float8 AS av FROM corpus
), matches AS (
  SELECT c.id,c.token_count, (c.term_counts ->> t.word)::int AS tf,
    count(*) OVER (PARTITION BY t.word) AS df,
    strpos(c.lexemes,:phrase)>0 AS exact
  FROM unnest(CAST(:terms AS text[])) t(word)
  JOIN corpus c ON c.term_counts ? t.word
), scored AS (
  SELECT id,exact,sum(
    ln(1.0+(n-df+0.5)/(df+0.5))*tf*2.2/(tf+1.2*(0.25+0.75*token_count/av))
  )::float8 AS score
  FROM matches CROSS JOIN stats
  WHERE NOT :quoted OR exact
  GROUP BY id,exact
)
SELECT id,score,exact FROM scored
ORDER BY score*(CASE WHEN exact THEN 1.5 ELSE 1 END) DESC,id LIMIT :cap
""")


def keywords(db, owner, scope, terms, phrase, quoted, cap, page=None, media=None):
    return db.execute(
        BM25,
        {
            "owner": owner,
            "page": page,
            "media": media,
            "doc": scope,
            "terms": terms,
            "phrase": phrase,
            "quoted": quoted,
            "cap": cap,
        },
    ).all()
