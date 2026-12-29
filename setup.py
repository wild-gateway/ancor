"""Build a standalone Ancor.app with py2app:  ./scripts/build-app.sh"""
from setuptools import setup

from ancor import APP_NAME, BUNDLE_ID, __version__

setup(
    app=["ancor_app.py"],
    name=APP_NAME,
    version=__version__,
    options={"py2app": {
        "iconfile": "resources/Ancor.icns",
        "packages": ["ancor"],
        "plist": {
            "CFBundleName": APP_NAME,
            "CFBundleDisplayName": APP_NAME,
            "CFBundleIdentifier": BUNDLE_ID,
            "CFBundleShortVersionString": __version__,
            "CFBundleVersion": __version__,
            "NSHumanReadableCopyright": "MIT License — Wild Gateway",
            "LSMinimumSystemVersion": "13.0",
            "NSHighResolutionCapable": True,
        },
    }},
    setup_requires=["py2app"],
)
