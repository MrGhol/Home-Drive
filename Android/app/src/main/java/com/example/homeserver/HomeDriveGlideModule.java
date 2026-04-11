package com.example.homeserver;

import android.content.Context;

import androidx.annotation.NonNull;

import com.bumptech.glide.Glide;
import com.bumptech.glide.Registry;
import com.bumptech.glide.annotation.GlideModule;
import com.bumptech.glide.integration.okhttp3.OkHttpUrlLoader;
import com.bumptech.glide.load.model.GlideUrl;
import com.bumptech.glide.module.AppGlideModule;
import com.example.homeserver.data.api.RetrofitClient;

import java.io.InputStream;

/**
 * Routes all Glide network loads through the shared OkHttp client so that
 * thumbnail and media requests carry the API key header.
 */
@GlideModule
public final class HomeDriveGlideModule extends AppGlideModule {

    @Override
    public void registerComponents(@NonNull Context context, @NonNull Glide glide, @NonNull Registry registry) {
        registry.replace(GlideUrl.class, InputStream.class,
                new OkHttpUrlLoader.Factory(RetrofitClient.getHttpClient(context)));
    }

    @Override
    public boolean isManifestParsingEnabled() {
        return false;
    }
}
