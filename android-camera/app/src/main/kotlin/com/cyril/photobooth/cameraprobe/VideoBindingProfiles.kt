package com.cyril.photobooth.cameraprobe

/** Essaie le profil 4:3 validé, puis le profil compatible précédent. */
internal object VideoBindingProfiles {
    fun bind(bind: (Boolean) -> Unit, onFailure: (String, Exception) -> Unit) {
        try {
            bind(true)
            return
        } catch (error: Exception) {
            onFailure("4:3", error)
        }
        bind(false)
    }
}
