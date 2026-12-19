"""Spacing slider, Size (S / M / L / XL) and the per-motif size badge."""
import numpy as np
import pytest

import PatternComposer2 as pc
from helpers import ALL_LAYOUTS, all_items, compose, coverage, mean_gap

ORDERED = ('grid', 'fulldrop', 'halfdrop', 'brick', 'stripe', 'lattice', 'trailing')
LOOSE = tuple(s for s in ALL_LAYOUTS if s not in ORDERED)


def main_items(result):
    """The motifs that carry the layout (small accents left out)."""
    return [it for it in result['items'] if it['role'] != 'filler']


def measure(shared, style, gap):
    results, _ = shared.compose(style, gap=gap)
    gaps = np.mean([mean_gap(main_items(r), shared.by_index) for r in results])
    cover = np.mean([coverage(r['items'], shared.by_index) for r in results])
    return gaps, cover


@pytest.mark.parametrize('style', ALL_LAYOUTS)
def test_spacing_widens_the_gaps(shared, style):
    """Every step of the slider moves the motifs further apart: Tight < Normal
    < Loose < Very wide (distance from a motif to its nearest neighbour)."""
    tight, normal, loose, wide = (measure(shared, style, g)[0] for g in (-1, 0, 1, 3))
    assert tight < normal, f'{style}: Tight {tight:.3f} not tighter than Normal {normal:.3f}'
    assert normal < loose < wide, f'{style}: gaps {normal:.3f} {loose:.3f} {wide:.3f}'
    assert wide > 1.3 * normal, f'{style}: Very wide only {wide / normal:.2f}x Normal'


@pytest.mark.parametrize('style', LOOSE)
def test_spacing_shows_more_background(shared, style):
    covers = [measure(shared, style, g)[1] for g in (-1, 0, 3)]
    assert covers[0] > covers[1] > covers[2], f'{style}: coverage {covers}'


def test_spacing_is_clamped_and_kept_per_run(composer):
    compose(composer, 'dense', gap=99)
    assert pc.spacing == pc.SPACING_RANGE[1]
    compose(composer, 'dense', gap=-99)
    assert pc.spacing == pc.SPACING_RANGE[0]
    compose(composer, 'dense')
    assert pc.spacing == 0.0, 'Spacing of an earlier run leaked into the next one'


def test_spacing_reaches_the_collection(composer):
    """Collection pieces honour Spacing too (the hero print)."""
    def hero_gap(gap):
        values = []
        for _ in range(3):
            composer.collection_count = 1       # same hero kind (allover) each time
            results, _ = compose(composer, 'collection', gap=gap)
            values.append(mean_gap(main_items(results[0]), composer.by_index))
        return np.mean(values)
    assert hero_gap(3) > 1.5 * hero_gap(0)


# --- Size S / M / L / XL ------------------------------------------------------

def mean_size(results):
    """Mean size of the main motifs (accents that fill holes left out)."""
    return float(np.mean([it['size'] for it in all_items(results) if it['role'] != 'filler']))


@pytest.mark.parametrize('style', ALL_LAYOUTS + ('collection',))
def test_size_makes_motifs_bigger(shared, style):
    small = mean_size(shared.compose(style, scale=0.75)[0])
    large = mean_size(shared.compose(style, scale=1.8)[0])
    assert large > 1.4 * small, f'{style}: XL {large:.3f} vs S {small:.3f}'


# --- per-motif size badge -------------------------------------------------------

def motif_size(composer, style, motif, factor):
    composer.set_size(motif.index, factor)
    results, _ = compose(composer, style)
    items = [it for it in all_items(results) if it['role'] != 'filler']
    mine = [it['size'] for it in items if it['motif'] == motif.index]
    others = [it['size'] for it in items if it['motif'] != motif.index]
    assert mine, f'{style}: motif left out with size {factor}'
    return np.mean(mine) / np.mean(others)


@pytest.mark.parametrize('style', ALL_LAYOUTS)
def test_size_badge_changes_one_motif(composer, motifs, style):
    """The badge makes that motif bigger / smaller compared with the others."""
    star = motifs['star']
    small = motif_size(composer, style, star, 0.7)
    big = motif_size(composer, style, star, 1.75)
    assert big > 1.6 * small, f'{style}: 175% gives {big:.2f}, 70% gives {small:.2f}'


def test_size_badge_snaps_to_allowed_values(composer, motifs):
    star = motifs['star']
    assert composer.set_size(star.index, 1.3) == 1.2
    assert composer.set_size(star.index, 9) == max(pc.MOTIF_SIZES)
    assert composer.set_size(star.index, 0.1) == min(pc.MOTIF_SIZES)


def test_size_badge_never_wider_than_the_tile(composer, motifs):
    rose = motifs['rose']
    composer.set_size(rose.index, max(pc.MOTIF_SIZES))
    results, _ = compose(composer, 'dense', scale=1.8)
    assert max(it['size'] for it in all_items(results)) <= pc.MAX_MOTIF_PX / pc.GRID * 1.2
