"""Extra original weights for the development-only official v2 reference."""

from concurrent.futures import ThreadPoolExecutor
from tools.conversion.fetch_models import BASE, fetch

FILES = [
    (BASE, "chinese-hubert-base/config.json", "0bb839d4b0cd2ad41cb13c6500fd660800aaefdf"),
    (
        BASE,
        "chinese-hubert-base/preprocessor_config.json",
        "409547bbb99588f69a603019a707505610fa38d3",
    ),
    (
        BASE,
        "chinese-hubert-base/pytorch_model.bin",
        "24164f129c66499d1346e2aa55f183250c223161ec2770c0da3d3b08cf432d3c",
    ),
    (BASE, "chinese-roberta-wwm-ext-large/config.json", "3ae58d7f0734373bb28d3b6b9d6858b34f600b4a"),
    (
        BASE,
        "chinese-roberta-wwm-ext-large/tokenizer.json",
        "9e77beb20869ea3b7850166fbc8cc7734662a017",
    ),
    (
        BASE,
        "chinese-roberta-wwm-ext-large/pytorch_model.bin",
        "e53a693acc59ace251d143d068096ae0d7b79e4b1b503fa84c9dcf576448c1d8",
    ),
    (
        "XXXXRT/GPT-SoVITS-Pretrained/resolve/0c47645e02a7bc3688d7b263b0042c81e3cd82cd",
        "G2PWModel.zip",
        "46292be0374a49308069233cd5c147ae4c41806558e4781a2467a31a4d8099da",
    ),
]
if __name__ == "__main__":
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(fetch, FILES))
