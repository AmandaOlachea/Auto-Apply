package app.autoapply.mobile;

import java.net.URI;
import java.net.URISyntaxException;
import java.util.Locale;

final class WorkspaceOrigin {
    private WorkspaceOrigin() {}

    static String parse(String address) {
        try {
            URI uri = new URI(address.trim()).parseServerAuthority();
            String path = uri.getRawPath();
            String host = uri.getHost();
            int port = uri.getPort();
            if (!"https".equalsIgnoreCase(uri.getScheme()) || host == null
                    || uri.getRawUserInfo() != null || uri.getRawQuery() != null
                    || uri.getRawFragment() != null || (!path.isEmpty() && !"/".equals(path))
                    || uri.getRawAuthority().endsWith(":") || port == 0 || port > 65535) {
                throw new IllegalArgumentException();
            }
            return new URI("https", null, host.toLowerCase(Locale.ROOT),
                    port == 443 ? -1 : port, null, null, null).toASCIIString();
        } catch (URISyntaxException | IllegalArgumentException exception) {
            throw new IllegalArgumentException("Enter the full HTTPS workspace address without a page or sign-in details.");
        }
    }
}
