"""Source acquisition: shared HTTP fetching and provider connectors (GLEIF, SEC EDGAR, Bundestag DIP,
federal court decisions via NeuRIS and rechtsprechung-im-internet.de).

The shared fetcher (`http`) and the original store (`data.original_store`) know
nothing about provider schemas; connectors own endpoints, identifiers and headers.
"""
