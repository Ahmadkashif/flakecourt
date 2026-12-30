// Written for this repository as an example.
import static org.junit.Assert.assertTrue;

import java.util.concurrent.CountDownLatch;
import org.junit.Test;

public class WorkerTest {
    @Test
    public void finishesInTime() throws Exception {
        CountDownLatch done = new CountDownLatch(1);
        new Thread(done::countDown).start();
        Thread.sleep(50);
        assertTrue(done.getCount() == 0);
    }

    @Test
    public void printsItsFields() {
        java.util.Map<String, String> m = new java.util.HashMap<>();
        m.put("name", "a");
        m.put("size", "b");
        org.junit.Assert.assertEquals("{\"name\":\"a\",\"size\":\"b\"}", toJson(m));
    }
}
