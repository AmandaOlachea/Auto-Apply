package app.autoapply.mobile;

public final class WorkspaceOriginTest {
    public static void main(String[] args) {
        String[][] valid = {
            {" https://Workspace.Example.invalid:443/ ", "https://workspace.example.invalid"},
            {"https://worker.test:8443", "https://worker.test:8443"},
            {"https://192.0.2.1", "https://192.0.2.1"},
            {"https://[fd00::1]:8787/", "https://[fd00::1]:8787"}
        };
        for (String[] row : valid) {
            if (!WorkspaceOrigin.parse(row[0]).equals(row[1])) throw new AssertionError(row[0]);
        }
        String[] invalid = {"", "workspace.invalid", "http://server.test", "file:///tmp",
                "javascript:alert(1)", "https://a.test@b.test", "https://a.test/path",
                "https://a.test/?token=x", "https://a.test/#inbox", "https://a.test:65536",
                "https://a.test:0", "https://a.test:", "https://a.test\\@b.test"};
        for (String input : invalid) {
            try {
                WorkspaceOrigin.parse(input);
                throw new AssertionError(input);
            } catch (IllegalArgumentException expected) { }
        }
        System.out.println("Verified 17 workspace address cases.");
    }
}
