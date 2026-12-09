from catalog import parse_bms_movie_url


def test_parse_bms_movie_info_url_with_city() -> None:
    result = parse_bms_movie_url("https://in.bookmyshow.com/movies/chennai/train/ET00522201")
    assert result == {
        "movie_name": "Train",
        "slug": "train",
        "event_code": "ET00522201",
    }


def test_parse_bms_movie_info_url_without_city() -> None:
    result = parse_bms_movie_url(
        "https://in.bookmyshow.com/movies/avengers-doomsday-3dtamil/ET00526291?ref=explore"
    )
    assert result == {
        "movie_name": "Avengers Doomsday 3dtamil",
        "slug": "avengers-doomsday-3dtamil",
        "event_code": "ET00526291",
    }


def test_parse_bms_buytickets_url_with_date() -> None:
    result = parse_bms_movie_url(
        "https://in.bookmyshow.com/movies/chennai/train/buytickets/ET00522201/20261209"
    )
    assert result == {
        "movie_name": "Train",
        "slug": "train",
        "event_code": "ET00522201",
    }


def test_parse_bms_buytickets_url_without_city_and_lowercase_et() -> None:
    result = parse_bms_movie_url("/movies/dune-part-three/buytickets/et00526290/")
    assert result == {
        "movie_name": "Dune Part Three",
        "slug": "dune-part-three",
        "event_code": "ET00526290",
    }


def test_parse_bms_buytickets_url_with_query_params() -> None:
    result = parse_bms_movie_url(
        "https://in.bookmyshow.com/movies/chennai/avengers-doomsday/buytickets/ET00526306/20261217"
        "?etCodes=ET00526306&language=english&refEventCode=ET00526306"
    )
    assert result == {
        "movie_name": "Avengers Doomsday",
        "slug": "avengers-doomsday",
        "event_code": "ET00526306",
    }


def test_parse_bms_invalid_urls_return_none() -> None:
    for bad_url in [
        "",
        "   ",
        "https://example.com/movies/chennai/train/ET00522201",
        "https://in.bookmyshow.com/explore/movies-chennai",
        "https://in.bookmyshow.com/movies/chennai/train",
        "https://in.bookmyshow.com/movies/ET00522201",
        "not a url",
    ]:
        assert parse_bms_movie_url(bad_url) is None
