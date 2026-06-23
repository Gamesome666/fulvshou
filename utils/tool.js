
/**
 * vite 请求 静态资源
 * @param {String} path 资源路径（e.g. /common/icon/user.png）
 * @returns {String} url
 */
export function useStaticRes(path) {
	return new URL(path, import.meta.url).href;
}

/**
 * 心率状态判断
 * @param {Number} val 心率值
 * @returns {String} 'low' | 'high' | 'normal'
 */
export function getHeartRateClass(val) {
	if (val < 60) return 'low';
	if (val > 100) return 'high';
	return 'normal';
}

/**
 * 血氧状态判断
 * @param {Number} val 血氧值 (%)
 * @returns {String} 'low' | 'high' | 'normal'
 */
export function getBloodOxygenClass(val) {
	if (val < 95) return 'low';
	if (val > 100) return 'high';
	return 'normal';
}

/**
 * 体温状态判断（保留兼容）
 */
export function getTempClass(val) {
	if (val < 36.0) return 'low';
	if (val > 37.3) return 'high';
	return 'normal';
}