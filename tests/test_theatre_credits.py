"""Credits from Off-Broadway house show pages (Dec 2026). The house sources had no credit line at
all; these pin the shapes the houses print (text taken from the live pages) and the junk the
reader must not mistake for a playwright or director."""

import json

from cultural_calendar import legacy as L
from cultural_calendar.theatre_credits import extract_house_credits


def _line(text, title):
    return [(p["role"], p["name"]) for p in extract_house_credits(text, title)]


def test_byline_with_cast():
    text = ("Menu Faydra by Sarah Ruhl directed by Les Waters with April Matthis, Julianne Moore, "
            "Campbell Scott and Seth Numrich Tickets")
    assert _line(text, "Faydra") == [
        ("Playwright", "Sarah Ruhl"), ("Director", "Les Waters"), ("Cast", "April Matthis"),
        ("Cast", "Julianne Moore"), ("Cast", "Campbell Scott"), ("Cast", "Seth Numrich")]


def test_all_caps_byline_and_title_case():
    text = "Menu WORK OF DEVOTION BY MIRANDA ROSE HALL DIRECTED BY SHAYOK MISHA CHOWDHURY Welcome to Work"
    assert _line(text, "Work of Devotion") == [
        ("Playwright", "Miranda Rose Hall"), ("Director", "Shayok Misha Chowdhury")]


def test_musical_byline_with_several_authors():
    text = "Finn A New Musical by Chris Nee, Michael Kooman, and Christopher Dimond Directed by Ryan Dobrin Tickets"
    assert _line(text, "Finn") == [
        ("Playwright", "Chris Nee"), ("Playwright", "Michael Kooman"),
        ("Playwright", "Christopher Dimond"), ("Director", "Ryan Dobrin")]


def test_byline_skips_producers_and_sponsors():
    text = ("God's Spies Produced by Red Bull Theater By Bill Cain Directed by Nathan Winkelstein "
            "Tickets: $76 Mix and Master is supported by Tri-State Cadillac")
    assert _line(text, "God's Spies") == [("Playwright", "Bill Cain"), ("Director", "Nathan Winkelstein")]


def test_possessive_title_finds_its_byline():
    text = "Clubbed Thumb's The Family Dog by Bailey Williams directed by Tara Ahmadinejad February 9, 2027"
    assert _line(text, "Clubbed Thumb's The Family Dog") == [
        ("Playwright", "Bailey Williams"), ("Director", "Tara Ahmadinejad")]


def test_combined_labels_and_source_author():
    text = ("The Years / (De jaren) Adapted and Directed by Eline Arbo Based on the book by "
            "Annie Ernaux MAR 19—APR 3, 2027")
    assert _line(text, "The Years") == [("Writer", "Eline Arbo"), ("Director", "Eline Arbo")]


def test_month_after_a_name_is_not_part_of_it_but_may_is_a_name():
    assert _line("The Shaughraun By Dion Boucicault Directed by Garry Hynes APR 17—MAY 16, 2027",
                 "The Shaughraun") == [("Playwright", "Dion Boucicault"), ("Director", "Garry Hynes")]
    assert _line("You Seem Sad April 3 - May 2, 2027 Written by Leah Nanako Winkler Directed by May Adrales",
                 "You Seem Sad") == [("Writer", "Leah Nanako Winkler"), ("Director", "May Adrales")]


def test_label_first_grid_and_honorifics_in_prose():
    rhino = ("Rhinoceros returns under the direction of Tony-winning director Diane Paulus. Playwright "
             "Eugène Ionesco Adaptation American Repertory Theater Translation Derek Prouse Director "
             "Diane Paulus Costume Design Anita Yavich")
    assert _line(rhino, "Rhinoceros") == [("Playwright", "Eugène Ionesco"), ("Director", "Diane Paulus")]
    charlie = ("You're a Good Man, Charlie Brown Directed by Tony Award winner Sam Pinkleton ( Oh, Mary! ) "
               "with music, lyrics, and book by Clark Gesner. Music Director Clint Ramos")
    assert ("Director", "Sam Pinkleton") in _line(charlie, "You're A Good Man, Charlie Brown")


def test_bios_and_prose_cast_are_not_credits():
    # A bio's "directed by David Cromer" is the playwright's earlier show.
    text = ("Wonder! A Woman Keeps A Secret by TALENE MONAHON Adapted from The Wonder by SUSANNA "
            "CENTLIVRE MAY 7 – JUNE 13, 2027 Talene Monahon (Playwright) is a Boston-born playwright. "
            "Her play premiered at Second Stage Theater, directed by David Cromer")
    assert _line(text, "Wonder! A Woman Keeps A Secret") == [("Playwright", "Talene Monahon")]
    # "starring Viola Davis and Chadwick Boseman" in a director's bio is not this show's cast.
    bio = ("Mix and Master Feb 2027 Playwright Dominique Morisseau Director Kamilah Forbes. She adapted "
           "Ma Rainey's Black Bottom, directed by George C. Wolfe, and starring Viola Davis and Chadwick Boseman.")
    assert _line(bio, "Mix and Master") == [
        ("Playwright", "Dominique Morisseau"), ("Director", "Kamilah Forbes")]


def test_unpunctuated_name_run_yields_nothing_rather_than_a_merge():
    text = "Penelope Music & Lyrics by ALEX BECHTEL Book by ALEX BECHTEL GRACE McLEAN EVA STEINMETZ Directed by EVA STEINMETZ"
    line = _line(text, "Penelope")
    assert ("Composer", "Alex Bechtel") in line and ("Director", "Eva Steinmetz") in line
    assert not any("Grace" in name for _, name in line if _ != "Cast")


def test_page_without_credits_gives_none():
    assert _line("Holidays at Irish Rep December 2026 Book Tickets", "Holidays at Irish Rep") == []


def test_written_and_directed_by_one_person_renders_once():
    people = json.dumps([{"name": "Aleshea Harris", "role": "Writer"},
                         {"name": "Aleshea Harris", "role": "Director"}])
    assert L.format_credits(people) == "Written and directed by Aleshea Harris"


def test_first_names_that_look_like_awards_survive():
    text = "Angels in America A Gay Fantasia on National Themes by Tony Kushner Directed by Tony Shalhoub"
    assert _line(text, "Angels in America") == [("Playwright", "Tony Kushner"), ("Director", "Tony Shalhoub")]
    assert _line("Too Bad For Her A New Play by Clare Barron directed by Anne Kauffman", "Too Bad For Her") == [
        ("Playwright", "Clare Barron"), ("Director", "Anne Kauffman")]


def test_window_edge_does_not_clip_a_word_into_a_name():
    filler = "x " * 150
    text = (f"Let 'Em Eat Cake {filler[:60]}Book by George S. Kaufman and Morrie Ryskind Featuring The "
            "Encores! Orchestra")
    # Put the window's edge inside "Featuring": the name must still end at "Ryskind".
    edge = len(text) - len("eaturing The Encores! Orchestra") - len("Let 'Em Eat Cake")
    line = [(p["role"], p["name"]) for p in extract_house_credits(text, "Let 'Em Eat Cake", span=edge)]
    assert ("Writer", "Morrie Ryskind") in line


def test_schedule_words_suffixes_and_companies():
    # Shapes that misread on the first live refresh (LCT, Vineyard, TFANA, Soho Rep, Transport Group).
    assert _line("Petra Directed by Tina Satter Begins March 3, 2027", "Petra") == [("Director", "Tina Satter")]
    assert ("Director", "Arin Arbus") in _line(
        "King Lear By William Shakespeare Directed by Arin Arbus When February 28", "King Lear")
    assert ("Director", "Jack Cummings III") in _line(
        "Beautiful Jolie Gabor Directed by Jack Cummings III", "Beautiful Jolie Gabor")
    assert _line("Horsegirl & Cowdaddy by DJ Hills directed by Adil Mansoor", "Horsegirl & Cowdaddy") == [
        ("Playwright", "DJ Hills"), ("Director", "Adil Mansoor")]
    assert ("Cast", "Signal Producing") not in _line(
        "Feast for the Dead by Madeline Easley directed by Tara Moses with Signal Producing", "Feast for the Dead")
