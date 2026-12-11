package com.cyril.photobooth.cameraprobe

import java.io.File
import java.util.concurrent.CountDownLatch

/** Session-only originals. A file cannot be evicted while a response uses it. */
internal class PhotoCache(private val capacity: Int = 8, private val dispose: (File) -> Unit = { it.delete(); Unit }) {
    class Entry {
        val ready = CountDownLatch(1)
        @Volatile var result: Result<File>? = null
        var users = 0
    }
    private val entries = LinkedHashMap<String, Entry>()
    private var closed = false

    @Synchronized fun acquire(id: String): Pair<Entry, Boolean>? {
        if (closed) return null
        entries[id]?.let { it.users++; return it to false }
        if (entries.size >= capacity) {
            val oldest = entries.entries.firstOrNull { it.value.ready.count == 0L && it.value.users == 0 }
                ?: return null
            entries.remove(oldest.key)
            oldest.value.result?.getOrNull()?.let(dispose)
        }
        val entry = Entry().also { it.users = 1 }
        entries[id] = entry
        return entry to true
    }

    @Synchronized fun complete(entry: Entry, result: Result<File>) {
        entry.result = result
        entry.ready.countDown()
        if (closed && entry.users == 0) result.getOrNull()?.let(dispose)
    }

    @Synchronized fun release(entry: Entry) {
        check(entry.users > 0)
        entry.users--
        if (closed && entry.users == 0) entry.result?.getOrNull()?.let(dispose)
    }

    @Synchronized fun close() {
        closed = true
        entries.values.forEach { if (it.users == 0) it.result?.getOrNull()?.let(dispose) }
        entries.clear()
    }
}
