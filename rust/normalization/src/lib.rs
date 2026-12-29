// Made from normalization/src/lib.rt by tools/to_rust.py. Change that file, not this one.
//! Unicode normalization.

/// Moves the mark at `from`, whose combining class is `class`, back over all marks before it with a higher class.
fn sink(codes: &mut [u32], from: usize, class: u8)
{
    let mark = codes[from];
    let mut place = from;
    while place > 0 {
        let before = codes[place - 1];
        if unicode::combining_class(before) <= class {
            return;
        }
        codes[place - 1] = mark;
        codes[place] = before;
        place -= 1;
    }
}

/// The lowest class above `class` that occurs, or 255, which no character has.
fn next_class(marks: &[u32], class: u8) -> u8
{
    let mut lowest = 255;
    for code in marks {
        let its = unicode::combining_class(*code);
        if its > class && its < lowest {
            lowest = its;
        }
    }
    lowest
}

/// Marks in the canonical order. It takes a pass for each class that occurs, so the time doesn't grow with the square of a run's
/// length.
fn by_class(marks: &[u32]) -> Vec<u32>
{
    let mut out: Vec<u32> = Vec::new();
    let mut class = 0;
    while class < 255 {
        class = next_class(marks, class);
        for code in marks {
            if unicode::combining_class(*code) == class {
                out.push(*code);
            }
        }
    }
    out
}

/// Sorts a run of marks by class.
fn settle(run: &mut [u32])
{
    let sorted = by_class(run);
    let mut index = 0;
    while index < run.len() {
        run[index] = sorted[index];
        index += 1;
    }
}

/// Where the marks end that start at `from`.
fn marks_end(codes: &[u32], from: usize) -> usize
{
    let mut end = from;
    while end < codes.len() {
        if unicode::combining_class(codes[end]) == 0 {
            return end;
        }
        end += 1;
    }
    end
}

/// Sorts the run of marks that begins at `start`, of which those before `next` were seen. It gives where the run ends, and the class of
/// its last mark.
fn settle_all(codes: &mut [u32], start: usize, next: usize) -> (usize, u8)
{
    let end = marks_end(codes, next);
    let (_, rest) = codes.split_at_mut(start);
    let (run, _) = rest.split_at_mut(end - start);
    settle(run);
    (end, unicode::combining_class(codes[end - 1]))
}

/// A run up to this length is ordered by moving marks one by one.
const SHORT: usize = 64;

/// Puts combining marks into the canonical order.
pub fn order(codes: &mut [u32])
{
    // The run of marks begins at `start`, and the last one before `next` has the class `last`.
    let mut last = 0;
    let mut start = 0;
    let mut next = 0;
    while next < codes.len() {
        let class = unicode::combining_class(codes[next]);
        if class == 0 {
            next += 1;
            start = next;
            last = 0;
            continue;
        }
        if class >= last {
            next += 1;
            last = class;
            continue;
        }
        if next - start < SHORT {
            sink(codes, next, class);
            next += 1;
            continue;
        }
        (next, last) = settle_all(codes, start, next + 1);
    }
}

/// Composes in place, and gives the length of the result, which is at the start.
fn compose_slice(codes: &mut [u32]) -> usize
{
    // What is before `write` is done. If `has`, its last starter is at `starter`. The marks after that have classes up to `last`.
    let len = codes.len();
    let mut read = 0;
    let mut write = 0;
    let mut has = false;
    let mut starter = 0;
    let mut last = 0;
    while read < len {
        let c = codes[read];
        let class = unicode::combining_class(c);
        read += 1;
        if has && (last < class || last == 0) {
            if let Some(composite) = composition::pair(codes[starter], c) {
                codes[starter] = composite;
                continue;
            }
        }
        codes[write] = c;
        if class == 0 {
            has = true;
            starter = write;
            last = 0;
        } else if class > last {
            last = class;
        }
        write += 1;
    }
    write
}

/// Replaces each starter and a character after it by their composite, if there is one. This gives a normalization form if the text
/// is decomposed and ordered.
pub fn compose(codes: &mut Vec<u32>)
{
    let len = compose_slice(codes);
    codes.truncate(len);
}

/// The full decomposition of a text in the canonical order: NFD, or NFKD if it is `compatibly`.
pub fn decompose(codes: &[u32], compatibly: bool) -> Vec<u32>
{
    let mut out: Vec<u32> = Vec::new();
    for code in codes {
        decomposition::decompose(&mut out, *code, compatibly);
    }
    order(&mut out);
    out
}

/// The canonical composition of a text's decomposition: NFC, or NFKC if it is `compatibly`.
pub fn normalize(codes: &[u32], compatibly: bool) -> Vec<u32>
{
    let mut out = decompose(codes, compatibly);
    compose(&mut out);
    out
}
