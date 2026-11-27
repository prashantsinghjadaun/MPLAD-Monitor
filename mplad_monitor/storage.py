"""Static files storage for production (WhiteNoise: hashed names + gzip/brotli)."""

from whitenoise.storage import CompressedManifestStaticFilesStorage


class StaticStorage(CompressedManifestStaticFilesStorage):
    """
    Same as CompressedManifestStaticFilesStorage, but ignores "sourceMappingURL" comments.
    The vendored Bootstrap/Chart.js files reference .map files that are not shipped in
    static/vendor, which would otherwise make "collectstatic" fail.
    """
    patterns = tuple(
        (ext, tuple(rule for rule in rules if "sourceMappingURL" not in str(rule)))
        for ext, rules in CompressedManifestStaticFilesStorage.patterns
    )
