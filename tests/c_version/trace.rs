//! Calls every public function of the Rust version, and prints a checksum for each block of calls. trace.c does the same with the C version.
//! Both have to print the same.
use unicode::types::Bidi;

struct Trace { sum: u64, state: u64 }

impl Trace {
    fn add(&mut self, value: u64) { self.sum = (self.sum ^ value).wrapping_mul(0x100000001b3); self.sum ^= self.sum >> 29; }
    fn show(&mut self, name: &str, block: u32) { println!("{name} {block} {:016x}", self.sum); self.sum = 0; }
    fn below(&mut self, limit: u32) -> u32 {
        self.state ^= self.state << 13; self.state ^= self.state >> 7; self.state ^= self.state << 17;
        ((self.state >> 32) % limit as u64) as u32
    }
    fn any_character(&mut self) -> u32 {
        match self.below(10) {
            0 | 1 => 0x300 + self.below(0x50),
            2 => 0x591 + self.below(0x90),
            3 => 0x41 + self.below(0x3a),
            4 => 0xc0 + self.below(0x300),
            5 => 0x1e00 + self.below(0x200),
            6 => 0xac00 + self.below(11200),
            7 => 0x1100 + self.below(0x100),
            8 => self.below(0x3000),
            _ => self.below(0x110010),
        }
    }
    fn all<T: Copy + Into<u64>>(&mut self, values: &[T]) { for &v in values { self.add(v.into()) } }
    fn list<T: Copy + Into<u64>>(&mut self, values: &[T]) { self.add(values.len() as u64); self.all(values); }

    fn properties(&mut self, c: u32) {
        let k = unicode::class(c);
        let bidi = |b: Option<Bidi>| b.map_or(255, |b| b as u8);
        self.all(&[unicode::category(c) as u8, k.category() as u8, unicode::combining_class(c), k.combining_class()]);
        self.all(&[bidi(unicode::bidi_class(c)), bidi(k.bidi_class())]);
        self.all(&[unicode::is_mirrored(c) as u8, k.is_mirrored() as u8, unicode::grapheme_break(c) as u8, k.grapheme_break() as u8]);
        self.all(&[unicode::conjunct(c) as u8, k.conjunct() as u8, unicode::is_default_ignorable(c) as u8, k.is_default_ignorable() as u8]);
        self.all(&[unicode::is_pictographic(c) as u8, k.is_pictographic() as u8, unicode::width(c), k.width()]);
        self.all(&[unicode::is_ambiguous(c) as u8, k.is_ambiguous() as u8, k.break_kind()]);
        self.all(&[unicode::uppercase(c), unicode::lowercase(c), unicode::titlecase(c)]);
        self.all(&[unicode::is_uppercase(c) as u8, unicode::is_lowercase(c) as u8, unicode::mapping_tag(c) as u8]);
    }
    fn encodings(&mut self, c: u32) {
        let mut room = [0; 8];
        self.add(utf8::size(c) as u64);
        let at = self.below(5) as usize;
        self.add(utf8::write(&mut room, at, c) as u64);
        let at = self.below(5) as usize;
        self.add(utf8::write_code_point(&mut room, at, c) as u64);
        self.list(&room);
        let mut out = Vec::new();
        let done = utf8::push(&mut out, c);
        self.add(done as u64);
        let done = utf8::push_code_point(&mut out, c);
        self.add(done as u64);
        self.list(&out);
    }
    fn decode(&mut self, text: &[u8]) {
        for at in 0..text.len() {
            let first = utf8::first(text, at);
            self.add(first.is_some() as u64);
            let (code, length) = first.unwrap_or((0, 0));
            self.add(code as u64);
            self.add(length as u64);
        }
        let codes = utf8::decode_all(text);
        self.add(codes.is_some() as u64);
        if let Some(codes) = codes { self.list(&codes) }
    }
    fn decompositions(&mut self, c: u32) {
        let mut out = Vec::new();
        decomposition::decompose(&mut out, c, false);
        decomposition::decompose(&mut out, c, true);
        self.list(&out);
        self.add(decomposition::stays(c) as u64);
    }
    fn compositions(&mut self, l: u32, c: u32) { self.add(composition::pair(l, c).unwrap_or(0xffffffff) as u64) }
    fn forms(&mut self, text: &[u32]) {
        for k in [false, true] {
            self.list(&normalization::decompose(text, k));
            let out = normalization::normalize(text, k);
            self.list(&out);
            let bytes = utf8::encode_all(&out);
            self.add(bytes.is_some() as u64);
            if let Some(bytes) = bytes { self.list(&bytes); self.decode(&bytes) }
            let mut all = text.to_vec();
            if k { normalization::compose(&mut all) }
            normalization::order(&mut all);
            self.list(&all);
            normalization::compose(&mut all);
            self.list(&all);
        }
    }
}

fn main() {
    let mut t = Trace { sum: 0, state: 88172645463325252 };
    for c in 0..0x111000 {
        t.properties(c); t.encodings(c); t.decompositions(c);
        if c % 4096 == 4095 { t.show("character", c / 4096) }
    }
    for _ in 0..100000 { let high = t.below(0x10000) << 16; let c = high | t.below(0x10000); t.properties(c); t.encodings(c); t.decompositions(c); }
    t.show("number", 0);
    for l in 0..0x3100 { for c in 0x2f0..0x350 { t.compositions(l, c) } }
    for l in 0xabff..0xd7a5 { for c in 0x11a6..0x11c4 { t.compositions(l, c) } }
    for l in 0x10ff..0x1114 { for c in 0x1160..0x1177 { t.compositions(l, c) } }
    t.show("pair", 0);
    for _ in 0..3000000 { let l = t.any_character(); let c = t.any_character(); t.compositions(l, c) }
    t.show("pair", 1);
    for a in 0..=255 {
        for b in 0..=255 { for _ in 0..24 {
            let edges = [0, 0x7f, 0x80, 0x8f, 0x9f, 0xbf, 0xc0, 0xff];
            let text = [a, b, edges[t.below(8) as usize], edges[t.below(8) as usize]];
            let length = 1 + t.below(4) as usize;
            t.decode(&text[..length]);
        } }
        t.show("bytes", a as u32);
    }
    for i in 0..60000 {
        let mut length = t.below(20);
        let marks = i % 50 == 0;    // long runs of marks, which are sorted in another way
        if marks { length = t.below(2000) }
        let text: Vec<u32> = (0..length).map(|_| if marks && t.below(300) != 0 { 0x300 + t.below(0x50) } else { t.any_character() }).collect();
        t.forms(&text);
        if i % 1000 == 999 { t.show("text", i / 1000) }
    }
}
