#!/usr/bin/env python3
"""
mapreduce_wordcount.py - the MapReduce model, in a few lines.

Chapter 10, Section 10.7 and Figure 10.5. MapReduce (and Spark) express a
computation as two functions:

  - map:    turn each input record into zero or more (key, value) pairs.
            Here: each word -> (word, 1).
  - reduce: combine all values for the same key.
            Here: sum the 1s -> the word's count.

The framework handles splitting the input, running the maps in parallel,
grouping by key ("shuffle"), and running the reduces. This script does the
same steps locally so you can see the data flow; on a cluster the map and
reduce tasks would run on different machines over gigabytes of input.
"""
from collections import defaultdict

SAMPLE = """
the quick brown fox jumps over the lazy dog
the dog barks and the fox runs
a quick fox is a clever fox
"""


def mapper(line):
    """Emit (word, 1) for each word in a line."""
    for word in line.split():
        yield (word.lower(), 1)


def shuffle(pairs):
    """Group values by key (what the framework does between map and reduce)."""
    groups = defaultdict(list)
    for key, value in pairs:
        groups[key].append(value)
    return groups


def reducer(key, values):
    """Combine the values for one key."""
    return (key, sum(values))


def map_reduce(text):
    # MAP (this is the part that runs in parallel across the cluster)
    pairs = []
    for line in text.strip().splitlines():
        pairs.extend(mapper(line))
    print(f"map produced {len(pairs)} (word, 1) pairs")

    # SHUFFLE: group by key
    groups = shuffle(pairs)
    print(f"shuffle grouped them into {len(groups)} distinct words")

    # REDUCE
    result = dict(reducer(k, v) for k, v in groups.items())
    return result


def main():
    counts = map_reduce(SAMPLE)
    print("\nWord counts (sorted by count, then word):")
    for word, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        print(f"  {word:<8} {n}")

    total = sum(counts.values())
    print(f"\ntotal words = {total}, distinct words = {len(counts)}")
    print("\nIn Spark this is literally:")
    print("  sc.textFile(path).flatMap(lambda l: l.split())")
    print("    .map(lambda w: (w, 1)).reduceByKey(lambda a, b: a + b)")


if __name__ == "__main__":
    main()
