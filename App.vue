<script>
import { useStore } from './utils/store.js';

export default {
  onLaunch: function() {
    console.log('App Launch - 福禄寿健康监测 (OneNET/weart)');
    const store = useStore();
    store.initApp();
  },
  onShow: function() {
    console.log('App Show');
  },
  onHide: function() {
    console.log('App Hide');
  }
}
</script>

<style>
/*每个页面公共css */
page {
  background-color: #f3f4f4;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
}
</style>
