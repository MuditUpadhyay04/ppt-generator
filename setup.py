from setuptools import setup, find_packages

setup(
    name="paper2report",
    version="0.1.0",
    packages=find_packages(),
    install_requires=[
        "anthropic>=0.40.0",
        "pdfplumber>=0.11.0",
        "PyMuPDF>=1.24.0",
        "python-docx>=1.1.0",
        "requests>=2.31.0",
        "beautifulsoup4>=4.12.0",
        "lxml>=5.0.0",
    ],
    entry_points={
        "console_scripts": [
            "paper2report=paper2report.cli:main",
        ],
    },
    python_requires=">=3.10",
)
