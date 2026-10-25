"""Source acquisition: shared HTTP fetching and provider connectors (GLEIF, SEC EDGAR).

The shared fetcher (`http`) and the original store (`data.original_store`) know
nothing about provider schemas; connectors own endpoints, identifiers and headers.
"""
