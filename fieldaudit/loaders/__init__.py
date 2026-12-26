"""One loader per public source. Each returns (rows, diagnostics): a list of
fieldaudit.table.Attempt and a dict of facts about the source that bear on
whether the tests are valid for it. Loaders only parse JSON. They never import
or execute anything from the downloaded files."""
