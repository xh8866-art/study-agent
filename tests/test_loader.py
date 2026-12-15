

def test_unglue_splits_numbers_stuck_to_words_but_not_sizes():
    from loader import _unglue

    assert _unglue("Wk 2–3OLTP databases") == "Wk 2–3 OLTP databases"
    assert _unglue("Wk 3NoSQL") == "Wk 3 NoSQL"
    for kept in ["a 10GB file", "S3Bucket", "H2O", "5Mbps link", "100 MB"]:
        assert _unglue(kept) == kept
